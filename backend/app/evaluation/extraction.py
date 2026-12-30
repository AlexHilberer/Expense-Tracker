"""Reads a stored receipt again with the model (no OCR) and scores the result against what the user confirmed."""
import time
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from .. import services
from ..config import Settings
from ..extraction import knowledge, llm, prompt, validate
from ..extraction.validate import _code
from ..extraction import rows as rowlib
from ..models import ExtractionRun

NAME_MATCH = 0.85   # similar names count as the same article when the amounts differ


def replay(db: Session, settings: Settings, run: ExtractionRun, profiles: list[dict]) -> dict:
    """The model's reading of the rows of `run`, with the learned examples of the other uploads only."""
    text = rowlib.render(run.rows)
    profile, how = knowledge.detect_store(text, profiles)
    examples = services.examples_provider(db, settings, run.upload_id)(profile['chain'], text) if profile else []
    instructions, trace = knowledge.build(text, profile, how, examples)
    started = time.monotonic()
    receipt, usage = llm.structured(settings, instructions=instructions, name='receipt', schema=prompt.SCHEMA,
                                    content=[{'type': 'input_text', 'text': 'Receipt rows:\n' + text}])
    return {'receipt': receipt, 'usage': usage, 'validation': validate.run(receipt, run.rows),
            'seconds': time.monotonic() - started, 'examples': len(examples)}


def _same(a, b, tol=0.0005) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(float(a) - float(b)) <= tol)


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or '').lower(), (b or '').lower()).ratio()


def align(truth: list[dict], pred: list[dict]) -> dict[int, int]:
    """Truth line -> predicted line, greedily: same printed amount first, else a very similar name."""
    taken, pairs = set(), {}
    for i, t in enumerate(truth):
        best, best_score = None, 0.0
        for j, p in enumerate(pred):
            if j in taken:
                continue
            name = _ratio(t['raw_text'], p['raw_text'])
            score = name + (1.0 if _same(t['line_total'], p['line_total'], 0.005) else 0.0)
            if score > best_score and (score >= 1.0 or name >= NAME_MATCH):
                best, best_score = j, score
        if best is not None:
            pairs[i] = best
            taken.add(best)
    return pairs


def _line_flags(t: dict, p: dict) -> dict[str, bool]:
    qty_ok = _same(t['quantity'] or 1, p['quantity'] or 1)
    unit_ok = _same(t['unit_price'], p['unit_price']) or ((t['unit_price'] is None or p['unit_price'] is None) and qty_ok and (t['quantity'] or 1) == 1)
    discounts = lambda x: sorted(round(float(d['amount']), 2) for d in x['discounts'] if not d['already_included'])
    return {'text': t['raw_text'] == p['raw_text'], 'quantity': qty_ok, 'unit_price': unit_ok, 'total': _same(t['line_total'], p['line_total'], 0.005),
            'type': t['type'] == p['type'], 'discounts': discounts(t) == discounts(p),
            'vat_code': _code(t['vat_code']) == _code(p['vat_code'])}


def score(truth: dict, pred: dict) -> dict:
    """Per receipt: header, every confirmed line (matched or missed), extra lines, receipt-level adjustments."""
    pairs = align(truth['lines'], pred['lines'])
    lines = []
    for i, t in enumerate(truth['lines']):
        flags = _line_flags(t, pred['lines'][pairs[i]]) if i in pairs else None
        lines.append({'matched': flags is not None, **(flags or {}),
                      'ok': bool(flags) and all(v for k, v in flags.items() if k != 'text')})
    adjustments = sorted(round(float(a['amount']), 2) for a in truth['receipt_adjustments']) == \
        sorted(round(float(a['amount']), 2) for a in pred['receipt_adjustments'])
    amounts = lambda x: sorted((x['method'], round(float(x['amount'] or 0), 2)) for x in x['payment_methods'])
    vat = lambda x: [round(float(v['gross']), 2) for v in x['vat'] if v['gross'] is not None and v['rate'] is not None]
    header = {'total': _same(truth['total'], pred['total'], 0.005), 'date': truth['date'] == pred['date'],
              'vat': all(g in vat(pred) for g in vat(truth)), 'payment': amounts(truth) == amounts(pred)}
    extra = len(pred['lines']) - len(pairs)
    return {'header': header, 'lines': lines, 'extra_lines': extra, 'adjustments': adjustments,
            'ok': all(header.values()) and all(l['ok'] for l in lines) and extra == 0 and adjustments}


def summarize(scores: list[dict]) -> dict:
    """Pooled numbers over receipts (lines of all receipts together)."""
    from . import metrics
    lines = [l for s in scores for l in s['lines']]
    matched = sum(l['matched'] for l in lines)
    extra = sum(s['extra_lines'] for s in scores)
    precision = matched / (matched + extra) if matched + extra else float('nan')
    recall = matched / len(lines) if lines else float('nan')
    f1 = 2 * precision * recall / (precision + recall) if matched else 0.0
    out = {'receipts': metrics.share([s['ok'] for s in scores]),
           'header_total': metrics.share([s['header']['total'] for s in scores]),
           'header_date': metrics.share([s['header']['date'] for s in scores]),
           'header_vat': metrics.share([s['header']['vat'] for s in scores]),
           'header_payment': metrics.share([s['header']['payment'] for s in scores]),
           'adjustments': metrics.share([s['adjustments'] for s in scores]),
           'line_precision': precision, 'line_recall': recall, 'line_f1': f1, 'lines': len(lines)}
    for key in ('ok', 'total', 'quantity', 'unit_price', 'type', 'discounts', 'vat_code', 'text'):
        out[f'line_{key}'] = metrics.share([bool(l.get(key)) for l in lines])
    return out
