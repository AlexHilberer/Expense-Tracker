"""Compare extraction results with hand-verified golden files.

Golden files: samples/golden/<file-stem>[#segN].json = {files, segment, verified, chain, rows, receipt}.
`python -m lab golden` writes them from a run with verified=false; check/fix the receipt by hand, then set
verified=true. Verified golden files are also the learned examples for the knowledge layer.
"""
import difflib
import json
import re
from pathlib import Path


def key_for(record) -> str:
    stem = Path(record['files'][0]).stem
    return stem + (f"#seg{record['segment']}" if record.get('segments', 1) > 1 else '')


def chain_of(p) -> str | None:
    return (p.get('trace') or {}).get('chain') or p.get('chain')


def to_golden(record) -> dict:
    """Full receipt + rows: a verified golden file doubles as a learned example (knowledge.py)."""
    p = record['primary']
    return {'files': record['files'], 'segment': record.get('segment', 0), 'verified': False,
            'chain': chain_of(p), 'rows': p.get('rows'), 'receipt': p['receipt']}


def _view(receipt) -> dict:
    return {
        'total': receipt.get('total'), 'tse_transaction': (receipt.get('tse') or {}).get('transaction_number'),
        'lines': [{'raw_text': l['raw_text'], 'line_total': l.get('line_total'),
                   'discounts': [{'amount': d['amount'], 'kind': d['kind']} for d in l.get('discounts') or []]}
                  for l in receipt.get('lines') or []],
        'receipt_adjustments': [{'amount': a['amount'], 'kind': a['kind']} for a in receipt.get('receipt_adjustments') or []],
    }


def _sig(line):
    return (round(line.get('line_total') or 0, 2),
            tuple(sorted((round(d['amount'], 2), d['kind']) for d in line.get('discounts') or [])))


def _name(s):
    return re.sub(r'\s+', ' ', s or '').strip()


def compare(record, golden) -> dict:
    got, want = _view(record['primary']['receipt']), _view(golden['receipt'])
    gl, rl = want['lines'], got['lines']
    sm = difflib.SequenceMatcher(a=[_sig(l) for l in gl], b=[_sig(l) for l in rl], autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    pairs = [(gl[b.a + k], rl[b.b + k]) for b in sm.get_matching_blocks() for k in range(b.size)]
    names = sum(1 for g, r in pairs if _name(g['raw_text']) == _name(r['raw_text']))
    adj = sorted((round(a['amount'], 2), a['kind']) for a in want['receipt_adjustments'])
    adj_got = sorted((round(a['amount'], 2), a['kind']) for a in got['receipt_adjustments'])
    return {
        'total_ok': want['total'] == got['total'],
        'tse_ok': want['tse_transaction'] in (None, got['tse_transaction']),
        'lines_expected': len(gl), 'lines_got': len(rl), 'lines_matched': matched,
        'names_exact': names, 'adjustments_ok': adj == adj_got,
        'perfect': (want['total'] == got['total'] and matched == len(gl) == len(rl) and adj == adj_got),
        'verified_golden': golden.get('verified', False),
    }


def load_golden(golden_dir) -> dict:
    return {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in Path(golden_dir).glob('*.json')}
