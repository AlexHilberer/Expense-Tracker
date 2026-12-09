"""Plausibility checks on an extracted receipt. They decide between auto-accept, second opinion and review.

Layered on purpose (SYSTEM_SKETCH.md 12e): the sum check alone is NOT enough - on a real photo the LLM
misread two prices whose errors cancelled out exactly (0,50->2,50 and 8,45->6,45) and the sum still matched.
The per-VAT-rate check and the OCR cross-check catch that.
"""
import re

TOL = 0.005


def _de(x: float) -> str:
    return f'{abs(x):.2f}'.replace('.', ',')


def _norm(s: str) -> str:
    # OCR variants: '3.97' for '3,97', spaces inside numbers ('2, 15')
    return re.sub(r'\s+', '', s).replace('.', ',')


def _code(c) -> str | None:
    if c is None:
        return None
    m = re.match(r'\s*([A-Za-z0-9]+)', str(c))
    return m.group(1).upper() if m else None


def _applied(line):
    """Discounts that are subtracted on the receipt (not mere savings info like Kaufland's 'Sie sparen ...')."""
    return [d for d in line.get('discounts') or [] if not d.get('already_included')]


def _check(name, status, detail='', lines=(), rows=()):
    """`lines`: indices of the affected receipt lines, `rows`: OCR row ids - so the UI can show where."""
    return {'check': name, 'status': status, 'detail': detail, 'lines': sorted(set(lines)), 'rows': list(dict.fromkeys(rows))}


_MONEY = re.compile(r'-?\d+,\d{2}(?!\d)')


def _uncovered(receipt: dict, rows: list[dict], total) -> list[str]:
    """Rows in the article area (above the first row with the total) that show an amount no line refers to."""
    used = {i for l in receipt.get('lines') or [] for i in l.get('source_rows') or []}
    used |= {i for l in receipt.get('lines') or [] for d in l.get('discounts') or [] for i in d.get('source_rows') or []}
    used |= {i for a in receipt.get('receipt_adjustments') or [] for i in a.get('source_rows') or []}
    out = []
    for r in rows:
        text = _norm(r['text'])
        if total is not None and _de(total) in text:
            break
        if r['id'] not in used and _MONEY.search(text):
            out.append(r['id'])
    return out


def _assign(unknown, gaps, limit=8):
    """All assignments of the code-less amounts to VAT codes that close every gap (brute force, small n)."""
    import itertools
    if len(unknown) > limit:
        return []
    codes = list(gaps)
    fits = []
    for combo in itertools.product(codes, repeat=len(unknown)):
        rest = dict(gaps)
        for (_, amount), code in zip(unknown, combo):
            rest[code] -= amount
        if all(abs(v) < TOL for v in rest.values()):
            fits.append(combo)
    return fits


def run(receipt: dict, rows: list[dict] | None) -> dict:
    lines = receipt.get('lines') or []
    adjustments = receipt.get('receipt_adjustments') or []
    total = receipt.get('total')
    results = []

    # 1. total present
    results.append(_check('total_present', 'pass' if total is not None else 'fail'))

    # 2. sum: lines + line discounts + receipt adjustments == total
    if total is not None:
        s = (sum(l.get('line_total') or 0 for l in lines)
             + sum(d['amount'] for l in lines for d in _applied(l))
             + sum(a['amount'] for a in adjustments))
        ok = abs(s - total) < TOL
        total_rows = [r['id'] for r in rows or [] if _de(total) in _norm(r['text'])][:1]
        results.append(_check('sum', 'pass' if ok else 'fail', f'Σ={s:.2f} total={total:.2f}',
                              rows=() if ok else total_rows))

    # 3. per VAT rate: Σ(line + its discounts) + VAT-reducing adjustments == gross in the VAT block
    # rows without a rate are the block's total line ('Summe'), not a VAT code
    vat = {_code(v.get('code')): v.get('gross') for v in receipt.get('vat') or []
           if v.get('gross') is not None and v.get('rate') is not None}
    vat.pop(None, None)
    if not vat:
        results.append(_check('vat_per_rate', 'skip', 'no VAT block'))
    else:
        sums, unknown, unknown_idx = {}, [], []   # unknown: (label, amount) without a usable VAT code
        for idx, l in enumerate(lines):
            code = _code(l.get('vat_code'))
            amount = (l.get('line_total') or 0) + sum(d['amount'] for d in _applied(l))
            if code in vat:
                sums[code] = sums.get(code, 0) + amount
            elif amount:
                unknown.append((l.get('raw_text'), amount))
                unknown_idx.append(idx)
        for a in adjustments:
            if a.get('reduces_vat_base'):
                code = _code(a.get('vat_code'))
                if code in vat:
                    sums[code] = sums.get(code, 0) + a['amount']
                else:
                    unknown.append((a.get('raw_text'), a['amount']))
        if len(vat) == 1 and unknown:
            # a single VAT rate: every line belongs to it, whatever code OCR read
            (only,) = vat
            sums = {only: sums.get(only, 0) + sum(a for _, a in unknown)}
            unknown = []
        gaps = {c: g - sums.get(c, 0) for c, g in vat.items()}
        bad = [f'{c}: Σ={sums.get(c, 0):.2f} vs {g:.2f}' for c, g in vat.items() if abs(gaps[c]) >= TOL]
        if not bad and not unknown:
            results.append(_check('vat_per_rate', 'pass', ', '.join(f'{c}={g:.2f}' for c, g in vat.items())))
        else:
            fits = _assign(unknown, gaps) if unknown else []
            if len(fits) == 1:   # exactly one way to close every gap -> codes are inferred, not guessed
                inferred = ', '.join(f'{name}->{code}' for (name, _), code in zip(unknown, fits[0]))
                results.append(_check('vat_per_rate', 'pass', f'inferred VAT codes: {inferred}'))
            elif len(fits) > 1:
                results.append(_check('vat_per_rate', 'skip', f'ambiguous VAT codes for: {[u[0] for u in unknown]}'))
            else:
                extra = f"; without VAT code: {[u[0] for u in unknown]}" if unknown else ''
                results.append(_check('vat_per_rate', 'fail', '; '.join(bad) + extra, lines=unknown_idx))

    # 4. quantity x unit price == line total
    bad = [i for i, l in enumerate(lines)
           if None not in (l.get('quantity'), l.get('unit_price'), l.get('line_total'))
           and l['quantity'] not in (0, 1)
           and abs(abs(l['quantity'] * l['unit_price']) - abs(l['line_total'])) > 0.011]   # deposit returns: sign
    results.append(_check('qty_x_price', 'fail' if bad else 'pass',
                          '; '.join(f"{lines[i]['raw_text']}: {lines[i]['quantity']}x{lines[i]['unit_price']}"
                                    f"≠{lines[i]['line_total']}" for i in bad),
                          lines=bad, rows=[r for i in bad for r in lines[i].get('source_rows') or []]))

    # 5./6. OCR cross-check: every amount must literally appear in its source rows (prevents invented numbers)
    if rows is None:
        results.append(_check('source_rows', 'skip', 'no rows (direct image reading)'))
        results.append(_check('ocr_crosscheck', 'skip', 'no rows (direct image reading)'))
    else:
        by_id = {r['id']: _norm(r['text']) for r in rows}
        missing, unknown_ids, not_found = [], [], []
        rows_lines, found_lines, found_rows = [], [], []

        def verify(idx, label, amount, ids):
            if not ids:
                missing.append(label)
                rows_lines.append(idx)
                return
            unknown = [i for i in ids if i not in by_id]
            unknown_ids.extend(unknown)
            if unknown and idx is not None:
                rows_lines.append(idx)
            if amount is not None and _de(amount) not in ''.join(by_id.get(i, '') for i in ids):
                not_found.append(f'{label}={_de(amount)} in {ids}')
                found_lines.append(idx)
                found_rows.extend(ids)

        for idx, l in enumerate(lines):
            verify(idx, l.get('raw_text'), l.get('line_total'), l.get('source_rows'))
            for d in l.get('discounts') or []:
                verify(idx, f"{l.get('raw_text')}/{d.get('raw_text', '')}", d['amount'], d.get('source_rows'))
        for a in adjustments:
            verify(None, a.get('raw_text'), a['amount'], a.get('source_rows'))
        status = 'fail' if missing or unknown_ids else 'pass'
        results.append(_check('source_rows', status,
                              '; '.join(filter(None, [missing and f'no rows: {missing}',
                                                      unknown_ids and f'unknown ids: {unknown_ids}'])),
                              lines=[i for i in rows_lines if i is not None]))
        if total is not None and _de(total) not in ''.join(by_id.values()):
            not_found.append(f'total={_de(total)}')
        results.append(_check('ocr_crosscheck', 'fail' if not_found else 'pass', '; '.join(not_found),
                              lines=[i for i in found_lines if i is not None], rows=found_rows))

    return {'ok': all(r['status'] != 'fail' for r in results), 'checks': results,
            'uncovered_rows': _uncovered(receipt, rows, total) if rows else []}
