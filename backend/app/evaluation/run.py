"""The evaluation: asks the model again for the receipts the user confirmed and scores it against the final state. Never writes."""
import hashlib
import json
import math
import subprocess

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import matching
from ..config import REPO_ROOT, Settings
from ..extraction import knowledge, prompt
from ..models import ExtractionRun, ReceiptItem
from . import extraction, gold, match, metrics

AUTO = 0.85   # the app's default for `match_auto_threshold`; the report also shows the sweep around it


def prompt_hash(settings: Settings) -> str:
    text = prompt.BASE + json.dumps(prompt.SCHEMA, sort_keys=True) + matching.INSTRUCTIONS + str(settings.llm_model) + str(settings.llm_reasoning_effort) + str(settings.examples_per_receipt)
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def git_sha() -> str:
    try:
        return subprocess.run(['git', '-C', str(REPO_ROOT), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip() or 'unknown'
    except OSError:
        return 'unknown'


def _agg(per_run: list[dict]) -> dict:
    """Mean and spread over runs for every plain number of a summary."""
    out = {}
    for key in per_run[0]:
        values = [r[key] for r in per_run]
        if isinstance(values[0], (int, float)):
            out[key] = dict(zip(('mean', 'sd'), metrics.mean_sd(values)))
    return out


def run_extraction(db: Session, settings: Settings, runs: int) -> dict:
    profiles = knowledge.load_profiles(settings.store_profiles_dir)
    cases = gold.extraction_cases(db)
    per_run, predictions = [], {}
    for n in range(runs):
        results = {}
        for c in cases:
            results[c['receipt_id']] = extraction.replay(db, settings, db.get(ExtractionRun, c['run_id']), profiles)
        per_run.append(results)
    report = {'cases': len(cases), 'problems': [], 'splits': {}}
    for split in ('dev', 'test'):
        part = [c for c in cases if c['split'] == split]
        if not part:
            continue
        scored = [[extraction.score(c['truth'], res[c['receipt_id']]['receipt']) for c in part] for res in per_run]
        summaries = [extraction.summarize(s) for s in scored]
        for res in per_run:
            summaries[per_run.index(res)] |= {
                'validation_pass': sum(res[c['receipt_id']]['validation']['ok'] for c in part) / len(part),
                'tokens': sum(res[c['receipt_id']]['usage']['input_tokens'] + res[c['receipt_id']]['usage']['output_tokens'] for c in part),
                'seconds': sum(res[c['receipt_id']]['seconds'] for c in part)}
        flips = [{c['receipt_id']: json.dumps([[l['raw_text'], l['line_total'], l['type'], l['quantity']] for l in res[c['receipt_id']]['receipt']['lines']]) for c in part} for res in per_run]
        report['splits'][split] = {'first_run': summaries[0], 'runs': _agg(summaries), 'flip_rate': metrics.flip_rate(flips) if runs > 1 else math.nan}
        for c, s in zip(part, scored[0]):
            predictions[f"receipt:{c['receipt_id']}"] = [1, int(s['ok'])]
            for k, l in enumerate(s['lines']):
                predictions[f"line:{c['receipt_id']}:{k}"] = [1, int(l['ok'])]
            if split == 'dev' and not s['ok']:
                report['problems'].append({'receipt_id': c['receipt_id'], 'header': s['header'], 'extra_lines': s['extra_lines'],
                                           'bad_lines': [k for k, l in enumerate(s['lines']) if not l['ok']]})
    report['predictions'] = predictions
    return report


def run_matching(db: Session, settings: Settings, runs: int) -> dict:
    cases = gold.matching_cases(db)
    parent = match.parents(db)
    users = {}
    for item_id, receipt_id in db.execute(select(ReceiptItem.id, ReceiptItem.receipt_id)):
        users[item_id] = receipt_id
    per_run = [{c['receipt_id']: match.replay(db, settings, c['receipt_id']) for c in cases} for _ in range(runs)]
    products_elsewhere = {}
    for c in cases:
        products_elsewhere[c['receipt_id']] = set(db.scalars(select(ReceiptItem.product_id).where(
            ReceiptItem.receipt_id != c['receipt_id'], ReceiptItem.product_id.is_not(None))))
    report = {'cases': len(cases), 'splits': {}, 'problems': []}
    predictions = {}
    for split in ('dev', 'test'):
        part = [c for c in cases if c['split'] == split]
        if not part:
            continue
        summaries, scored_runs = [], []
        for res in per_run:
            rows = []
            for c in part:
                for g in c['items']:
                    pred = res[c['receipt_id']]['items'].get(g['item_id'])
                    rows.append((c, g, pred, match.score_item(g, pred, parent, products_elsewhere[c['receipt_id']])))
            scored_runs.append(rows)
            leaf = [s['leaf'] for *_, s in rows]
            confident = [(p['confidence'], s['leaf']) for _, _, p, s in rows if p]
            ece, table = metrics.calibration([c for c, _ in confident], [ok for _, ok in confident])
            auto = [s['leaf'] for _, _, p, s in rows if p and p['confidence'] >= AUTO]
            strong = [s['leaf'] for _, g, _, s in rows if g['strong']]
            summaries.append({
                'items': len(rows), 'leaf': sum(leaf) / len(leaf), 'parent': sum(s['parent'] for *_, s in rows) / len(rows),
                'root': sum(s['root'] for *_, s in rows) / len(rows), 'product': sum(s['product'] for *_, s in rows) / len(rows),
                'answered': sum(s['answered'] for *_, s in rows) / len(rows),
                'leaf_strong': sum(strong) / len(strong) if strong else math.nan, 'ece': ece,
                'auto_share': len(auto) / len(rows), 'auto_leaf': sum(auto) / len(auto) if auto else math.nan,
                'new_product_rate': sum(p['is_new'] for _, _, p, _ in rows if p) / len(rows),
                'tokens': sum(res[c['receipt_id']]['tokens'] for c in part), 'rounds': sum(res[c['receipt_id']]['rounds'] for c in part) / len(part),
                'tool_calls': sum(res[c['receipt_id']]['tool_calls'] for c in part) / len(part)})
            summaries[-1]['calibration'] = table
        first = scored_runs[0]
        flips = [{g['item_id']: (res[c['receipt_id']]['items'].get(g['item_id']) or {}).get('category') for c in part for g in c['items']} for res in per_run]
        report['splits'][split] = {'first_run': summaries[0], 'runs': _agg([{k: v for k, v in s.items() if k != 'calibration'} for s in summaries]),
                                   'leaf_interval': metrics.share([s['leaf'] for *_, s in first]), 'flip_rate': metrics.flip_rate(flips) if runs > 1 else math.nan}
        for c, g, p, s in first:
            predictions[f"item:{g['item_id']}"] = [g['category'], p['category'] if p else None]
            if split == 'dev' and not s['leaf']:
                report['problems'].append({'receipt_id': c['receipt_id'], 'item_id': g['item_id'], 'strong': g['strong'], 'parent_ok': s['parent'],
                                           'confidence': p['confidence'] if p else None, 'new_product': p['is_new'] if p else None})
    report['predictions'] = predictions
    return report


def evaluate(db: Session, settings: Settings, runs: int = 1, extraction_on: bool = True, matching_on: bool = True) -> dict:
    report = {'tasks': {}, 'predictions': {}, 'problems': {}}
    if extraction_on:
        report['tasks']['extraction'] = run_extraction(db, settings, runs)
    if matching_on:
        report['tasks']['matching'] = run_matching(db, settings, runs)
    for name, part in report['tasks'].items():
        report['predictions'][name] = part.pop('predictions')
        report['problems'][name] = part.pop('problems')
    report |= {'runs': runs, 'receipts': len(gold.verified_receipts(db)), 'prompt_hash': prompt_hash(settings), 'git_sha': git_sha()}
    db.rollback()
    return report
