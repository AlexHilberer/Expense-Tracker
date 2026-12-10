"""Store knowledge as DATA. Nothing store-specific lives in code:
- profiles: store_profiles/*.yaml (names, identifiers, optional short layout notes)
- learned examples: verified receipts of the same chain (rows + corrected result) as few-shot examples
"""
import json
import re
from pathlib import Path

import yaml

from . import prompt

EXAMPLE_ROW_LIMIT = 70
_cache: dict = {}


def load_profiles(profile_dir: Path) -> list[dict]:
    """Re-read when any profile file changes (edit YAML -> effective on the next receipt)."""
    files = sorted(Path(profile_dir).glob('*.yaml'))
    stamp = tuple((f.name, f.stat().st_mtime) for f in files)
    if _cache.get('stamp') != stamp:
        _cache['stamp'] = stamp
        _cache['profiles'] = [yaml.safe_load(f.read_text(encoding='utf-8')) for f in files]
    return _cache['profiles']


def detect_store(text: str, profiles: list[dict]):
    """Identifiers (VAT ID, tax number, till-serial prefix) beat names. Case-sensitive on purpose."""
    for prof in profiles:
        if any(i and i in text for i in prof.get('identifiers') or []):
            return prof, 'identifier'
    matches = [(len(name), prof) for prof in profiles for name in prof.get('names') or []
               if re.search(r'(?<![A-Za-z])' + re.escape(name) + r'(?![A-Za-z])', text)]
    if matches:
        return max(matches, key=lambda m: m[0])[1], 'name'      # 'Globus Baumarkt' beats 'Globus'
    return None, None


def similarity(a: str, b: str) -> float:
    ta, tb = (set(re.findall(r'[a-zäöüß]{3,}', x.lower())) for x in (a, b))
    return len(ta & tb) / (len(ta | tb) or 1)


def render_example(ex: dict) -> str:
    rows = ex['rows'][:EXAMPLE_ROW_LIMIT]
    r = ex['receipt']
    compact = {
        'lines': [{k: l.get(k) for k in ('raw_text', 'type', 'quantity', 'unit', 'unit_price', 'line_total',
                                         'vat_code', 'store_section', 'source_rows', 'discounts')} for l in r['lines']],
        'receipt_adjustments': r.get('receipt_adjustments') or [],
    }
    return (f"--- Example (receipt #{ex['receipt_id']}, verified) ---\nRows:\n"
            + '\n'.join(f"{x['id']}: {x['text']}" for x in rows)
            + '\nCorrect output (lines and adjustments only):\n' + json.dumps(compact, ensure_ascii=False))


def build(text: str, profile: dict | None, how: str | None, examples: list[dict]) -> tuple[str, dict]:
    """Returns (instructions, trace). The trace is shown in the debug view."""
    trace = {'chain': profile and profile.get('chain'), 'detected_by': how,
             'profile_version': None, 'examples': [e['receipt_id'] for e in examples]}
    parts = [prompt.BASE]
    if profile and profile.get('layout_notes'):
        parts.append(f"Store-specific notes ({profile['chain']}, profile v{profile.get('version')}):\n"
                     f"{profile['layout_notes']}")
        trace['profile_version'] = profile.get('version')
    if examples:
        parts.append('Verified examples from the same store (follow their conventions; the numbers of the new '
                     'receipt come ONLY from its own rows):\n\n' + '\n\n'.join(render_example(e) for e in examples))
    return '\n\n'.join(parts), trace
