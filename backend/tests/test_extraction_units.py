"""Pure logic: row reconstruction, checks, store detection. No DB, no network."""
from app.extraction import knowledge, rows, validate


def _line(text, x, y, w=None, h=20):
    w = w or len(text) * 11
    return {'content': text, 'polygon': [x, y, x + w, y, x + w, y + h, x, y + h]}


def _receipt_lines(x0, prefix):
    out, y = [], 0
    for i in range(8):
        out.append(_line(f'{prefix} Artikel {i}', x0, y))
        out.append(_line(f'{i + 1},99 A', x0 + 300, y + 2))
        y += 30
    return out


def test_rows_cluster_name_and_price_into_one_row():
    res = [{'pages': [{'pageNumber': 1, 'lines': [_line('Milch', 0, 0), _line('1,19 B', 300, 3)]}]}]
    r = rows.from_docint(res)
    assert len(r) == 1 and r[0]['text'].startswith('Milch') and r[0]['text'].endswith('1,19 B')
    assert r[0]['doc'] == 0 and r[0]['segment'] == 0


def test_side_by_side_receipts_are_split_into_segments():
    res = [{'pages': [{'pageNumber': 1, 'lines': _receipt_lines(0, 'Links') + _receipt_lines(900, 'Rechts')}]}]
    segs = rows.segments(rows.from_docint(res))
    assert len(segs) == 2
    assert all('Links' in r['text'] for r in segs[0]) and all('Rechts' in r['text'] for r in segs[1])


def test_multiple_photos_are_one_receipt_with_doc_index():
    a = {'pages': [{'pageNumber': 1, 'lines': _receipt_lines(0, 'Oben')}]}
    b = {'pages': [{'pageNumber': 1, 'lines': _receipt_lines(0, 'Unten')}]}
    r = rows.from_docint([a, b])
    assert {x['segment'] for x in r} == {0} and {x['doc'] for x in r} == {0, 1}


def _receipt(lines, total, vat, adjustments=()):
    return {'lines': lines, 'total': total, 'vat': vat, 'receipt_adjustments': list(adjustments)}


def _l(name, amount, code, rows_, discounts=()):
    return {'raw_text': name, 'line_total': amount, 'vat_code': code, 'quantity': None, 'unit_price': None,
            'source_rows': rows_, 'discounts': list(discounts)}


ROWS = [{'id': 'R001', 'text': 'Milch 1,19 B'}, {'id': 'R002', 'text': 'Rabatt 30% -0,36'},
        {'id': 'R003', 'text': 'Spülmittel 2,00 A'}, {'id': 'R004', 'text': 'Gurken 0,70 :'},
        {'id': 'R005', 'text': 'SUMME 2,83'}]


def test_checks_pass_with_discount_and_vat():
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001'], [{'amount': -0.36, 'kind': 'markdown_sticker',
                                                       'source_rows': ['R002']}]),
                    _l('Spülmittel', 2.0, 'A', ['R003'])], 2.83,
                   [{'code': 'A', 'rate': 19, 'gross': 2.0}, {'code': 'B', 'rate': 7, 'gross': 0.83}])
    v = validate.run(rec, ROWS)
    assert v['ok'], v


def test_already_included_savings_are_not_subtracted_twice():
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001'], [{'amount': -0.36, 'kind': 'markdown_sticker',
                                                       'already_included': True, 'source_rows': ['R002']}])], 1.19,
                   [{'code': 'B', 'rate': 7, 'gross': 1.19}])
    assert validate.run(rec, ROWS)['ok']


def test_missing_vat_code_is_inferred_when_unique():
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001']), _l('Gurken', 0.70, None, ['R004'])], 1.89,
                   [{'code': 'A', 'rate': 19, 'gross': 0.0}, {'code': 'B', 'rate': 7, 'gross': 1.89}])
    c = {c['check']: c for c in validate.run(rec, ROWS)['checks']}['vat_per_rate']
    assert c['status'] == 'pass' and 'Gurken->B' in c['detail']


def test_a_vat_code_without_a_printed_rate_still_counts_when_an_article_carries_it():
    rec = _receipt([_l('Milch', 1.89, 'B', ['R001']), _l('Spülmittel', 6.0, 'A', ['R003'])], 7.89,
                   [{'code': 'A', 'rate': 19, 'gross': 6.0}, {'code': 'B', 'rate': None, 'gross': 1.89}])
    c = {c['check']: c for c in validate.run(rec, ROWS)['checks']}['vat_per_rate']
    assert c['status'] == 'pass', c


def test_vat_total_line_is_not_a_vat_code():
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001'])], 1.19,
                   [{'code': 'B', 'rate': 7, 'gross': 1.19}, {'code': 'Summe', 'rate': None, 'gross': 1.19}])
    assert validate.run(rec, ROWS)['ok']


def test_invented_amount_fails_ocr_crosscheck_even_if_sum_matches():
    rec = _receipt([_l('Milch', 2.19, 'B', ['R001'])], 2.19, [{'code': 'B', 'rate': 7, 'gross': 2.19}])
    v = validate.run(rec, ROWS)
    assert not v['ok']
    assert {c['check']: c['status'] for c in v['checks']}['ocr_crosscheck'] == 'fail'


PROFILES = [{'chain': 'netto', 'version': 1, 'names': ['NETTO-ONLINE', 'Marken-Discount'], 'identifiers': ['NTO-000']},
            {'chain': 'lidl', 'version': 1, 'names': ['LIDL'], 'identifiers': ['DE813388823']}]


def test_store_detection_prefers_identifiers_and_ignores_vat_table_words():
    assert knowledge.detect_store('MwSt Brutto Netto\nLIDL', PROFILES)[0]['chain'] == 'lidl'
    assert knowledge.detect_store('Seriennr. Kasse: NTO-000-04004-2', PROFILES) == (PROFILES[0], 'identifier')
    assert knowledge.detect_store('Brutto Netto', PROFILES) == (None, None)


def test_build_adds_profile_notes_and_examples_to_the_prompt():
    prof = {**PROFILES[0], 'layout_notes': 'Quantity row before the article.'}
    ex = {'receipt_id': 7, 'rows': [{'id': 'R001', 'text': 'Milch 1,19 B'}],
          'receipt': {'lines': [{'raw_text': 'Milch', 'line_total': 1.19}], 'receipt_adjustments': []}}
    instructions, trace = knowledge.build('rows', prof, 'name', [ex])
    assert 'Quantity row before the article.' in instructions and 'receipt #7' in instructions
    assert trace == {'chain': 'netto', 'detected_by': 'name', 'profile_version': 1, 'examples': [7]}


def test_deposit_return_quantity_check_ignores_sign():
    line = {**_l('Pfandrückgabe', -3.25, 'A', ['R001']), 'quantity': 13, 'unit_price': 0.25}
    c = {c['check']: c for c in validate.run(_receipt([line], -3.25, []), None)['checks']}
    assert c['qty_x_price']['status'] == 'pass'


def test_single_vat_rate_ignores_misread_codes():
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001']), _l('Kekse', 0.70, '8', ['R004'])], 1.89,
                   [{'code': '7%', 'rate': 7, 'gross': 1.89}])
    assert {c['check']: c for c in validate.run(rec, ROWS)['checks']}['vat_per_rate']['status'] == 'pass'


def test_failing_checks_point_at_the_lines_and_rows():
    lines = [_l('Milch', 2.19, 'B', ['R001']), _l('Spülmittel', 2.0, 'A', ['R003'])]
    lines[1].update(quantity=2, unit_price=1.5)
    c = {c['check']: c for c in validate.run(_receipt(lines, 4.19, []), ROWS)['checks']}
    assert (c['ocr_crosscheck']['lines'], c['ocr_crosscheck']['rows']) == ([0], ['R001'])
    assert (c['qty_x_price']['lines'], c['qty_x_price']['rows']) == ([1], ['R003'])
    assert c['sum']['lines'] == [] and c['total_present']['rows'] == []


def test_amount_rows_no_line_refers_to_are_reported_above_the_total_only():
    rows_ = ROWS + [{'id': 'R006', 'text': 'Bar 5,00'}]
    rec = _receipt([_l('Milch', 1.19, 'B', ['R001']), _l('Spülmittel', 2.0, 'A', ['R003'])], 2.83, [])
    v = validate.run(rec, rows_)
    assert v['uncovered_rows'] == ['R002', 'R004']     # R006 (payment) comes after the total row


def test_store_detection_prefers_the_most_specific_name():
    profiles = [{'chain': 'globus', 'names': ['Globus'], 'identifiers': []},
                {'chain': 'globus_baumarkt', 'names': ['Globus Baumarkt'], 'identifiers': []}]
    assert knowledge.detect_store('Globus Baumarkt Musterstadt', profiles)[0]['chain'] == 'globus_baumarkt'
    assert knowledge.detect_store('Globus SB-Warenhaus', profiles)[0]['chain'] == 'globus'
