"""Store knowledge as DATA (SYSTEM_SKETCH.md 12f): profiles in profiles/*.yaml and verified examples
(golden files with "verified": true). Nothing store-specific lives in code.

Modes (for the comparison generic vs. profile vs. learned examples):
  none      generic rules only
  profile   + layout notes of the detected store's profile
  examples  + 1..k verified example receipts of the same store (few-shot, leave-one-out)
  both      profile + examples
"""
import json
import re
from pathlib import Path

import yaml

from . import prompt

ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = (ROOT / '../../store_profiles').resolve()   # shared with the app
GOLDEN_DIR = (ROOT / '../../samples/golden').resolve()
MODES = ('none', 'profile', 'examples', 'both')
EXAMPLE_ROW_LIMIT = 70


def load_profiles(profile_dir=PROFILE_DIR) -> list[dict]:
    return [yaml.safe_load(p.read_text(encoding='utf-8')) for p in sorted(Path(profile_dir).glob('*.yaml'))]


def detect_store(text: str, profiles: list[dict]):
    """Identifiers (VAT ID, tax number, till-serial prefix) beat names. Case-sensitive on purpose:
    'Netto' also appears in every VAT table ('Brutto Netto MwSt')."""
    for prof in profiles:
        if any(i in text for i in prof.get('identifiers') or []):
            return prof, 'identifier'
    for prof in profiles:
        for name in prof.get('names') or []:
            if re.search(r'(?<![A-Za-z])' + re.escape(name) + r'(?![A-Za-z])', text):
                return prof, 'name'
    return None, None


def load_golden(golden_dir=GOLDEN_DIR) -> dict:
    d = Path(golden_dir)
    return {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in d.glob('*.json')} if d.is_dir() else {}


def _identity(g: dict):
    """Two golden files describe the same purchase if fiscal transaction (or total+date) match."""
    r = g.get('receipt') or {}
    tse = (r.get('tse') or {}).get('transaction_number')
    return ('tse', tse, r.get('date')) if tse else ('total', r.get('total'), r.get('date'))


def _tokens(text: str) -> set:
    return set(re.findall(r'[a-zäöüß]{3,}', text.lower()))


def select_examples(chain: str, text: str, current_key: str | None, golden: dict, k: int = 1) -> list[tuple[str, dict]]:
    """Verified receipts of the same chain, most similar rows first. Leave-one-out: never the receipt itself,
    nor another photo of the same purchase."""
    stem = current_key.split('#')[0] if current_key else None
    banned = {_identity(g) for kk, g in golden.items() if stem and kk.split('#')[0] == stem}
    want = _tokens(text)
    cands = []
    for key, g in golden.items():
        if (stem and key.split('#')[0] == stem) or not g.get('verified') or g.get('chain') != chain or not g.get('rows'):
            continue
        if _identity(g) in banned:   # another photo of the same purchase
            continue
        have = _tokens('\n'.join(r['text'] for r in g['rows']))
        cands.append((len(want & have) / (len(want | have) or 1), key, g))
    cands.sort(key=lambda c: -c[0])
    return [(key, g) for _, key, g in cands[:k]]


def _render_example(key: str, g: dict) -> str:
    rows = g['rows'][:EXAMPLE_ROW_LIMIT]
    r = g['receipt']
    compact = {
        'lines': [{k: l.get(k) for k in ('raw_text', 'type', 'quantity', 'unit', 'unit_price', 'line_total',
                                         'vat_code', 'store_section', 'source_rows', 'discounts')} for l in r['lines']],
        'receipt_adjustments': r.get('receipt_adjustments') or [],
    }
    return (f'--- Example ({key}, verified) ---\nRows:\n' + '\n'.join(f"{x['id']}: {x['text']}" for x in rows)
            + '\nCorrect output (lines and adjustments only):\n' + json.dumps(compact, ensure_ascii=False))


def build(text: str, mode: str = 'both', current_key: str | None = None, golden: dict | None = None,
          profiles: list[dict] | None = None, k: int = 1) -> tuple[str, dict]:
    """Returns (instructions, trace). The trace is shown in the debug view."""
    profiles = load_profiles() if profiles is None else profiles
    golden = load_golden() if golden is None else golden
    prof, how = detect_store(text, profiles)
    trace = {'mode': mode, 'chain': prof and prof['chain'], 'detected_by': how,
             'profile_version': None, 'examples': []}
    parts = [prompt.BASE]
    if prof and mode in ('profile', 'both') and prof.get('layout_notes'):
        parts.append(f"Store-specific notes ({prof['chain']}, profile v{prof.get('version')}):\n{prof['layout_notes']}")
        trace['profile_version'] = prof.get('version')
    if prof and mode in ('examples', 'both'):
        examples = select_examples(prof['chain'], text, current_key, golden, k)
        if examples:
            parts.append('Verified examples from the same store (follow their conventions; the numbers of the new '
                         'receipt come ONLY from its own rows):\n' + '\n\n'.join(_render_example(kk, g) for kk, g in examples))
            trace['examples'] = [kk for kk, _ in examples]
    return '\n\n'.join(parts), trace
