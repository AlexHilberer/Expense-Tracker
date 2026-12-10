"""End-to-end through the API with a fake extraction pipeline and a fake LLM (DB is real)."""
import copy
import io
import re

from PIL import Image

from app import matching, worker
from tests.fakes import RECEIPT, explorer, jpeg, upload_files, upload_receipt

def test_upload_extract_match_and_read_back(client, fakes):
    up = upload_files(client, jpeg(1), jpeg(2))
    assert up['status'] == 'queued' and len(up['documents']) == 2
    assert worker.drain() == 2                                   # extract + match
    up = client.get(f"/api/uploads/{up['id']}").json()
    assert up['status'] == 'done' and len(up['receipts']) == 1
    rid = up['receipts'][0]['id']
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'done' and r['validation']['ok'] and r['store']['chain'] == 'netto'
    kakao, deposit = r['items']
    assert kakao['paid_total'] == 1.25 and kakao['discounts'][0]['kind'] == 'markdown_sticker'
    assert kakao['product']['name'] == 'Kakao' and kakao['match_source'] == 'llm' and not kakao['needs_review']
    assert deposit['type'] == 'deposit' and deposit['product'] is None
    assert client.get(f"/api/documents/{r['documents'][0]['id']}/file").status_code == 200
    doc_id = r['documents'][0]['id']
    thumb = client.get(f'/api/documents/{doc_id}/thumb')
    assert thumb.status_code == 200 and thumb.headers['content-type'] == 'image/jpeg' and 'immutable' in thumb.headers['cache-control']
    assert client.get(f"/api/receipts/{rid}").json()['documents'][0]['id'] == doc_id
    assert client.get('/api/receipts').json()[0]['thumb'].endswith('/thumb')
    dbg = client.get(f'/api/receipts/{rid}/debug').json()
    assert dbg['runs'][0]['rows'][0]['id'] == 'R001' and dbg['runs'][0]['trace']['matching']['llm'] == 1


def test_same_file_twice_is_a_level1_duplicate(client, fakes):
    upload_files(client, jpeg(3))
    worker.drain()
    again = upload_files(client, jpeg(3))
    assert again['status'] == 'duplicate_file' and worker.drain() == 0


def test_same_purchase_other_photo_is_tse_duplicate_and_can_be_resolved(client, fakes):
    upload_files(client, jpeg(4))
    worker.drain()
    second = upload_files(client, jpeg(5))
    worker.drain()
    rid = client.get(f"/api/uploads/{second['id']}").json()['receipts'][0]['id']
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'needs_review' and r['duplicate_level'] == 'tse'
    assert client.get('/api/stats/overview').json()['receipts'] == 1       # suspected duplicate not counted
    assert any(x['kind'] == 'duplicate' for x in client.get('/api/review').json()['receipts'][0]['review_reasons'])
    r = client.post(f'/api/receipts/{rid}/duplicate', json={'resolution': 'same_purchase'}).json()
    assert r['status'] == 'duplicate'
    assert client.get('/api/stats/overview').json()['receipts'] == 1       # duplicates are not counted


def test_failed_checks_go_to_review_and_correction_becomes_learned_example(client, fakes):
    fakes.receipt['lines'][0]['line_total'] = 2.79                  # misread price: sum and OCR check fail
    up = upload_files(client, jpeg(6))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'needs_review' and {x['check'] for x in r['review_reasons']} >= {'sum', 'ocr_crosscheck'}
    fixed = r['json']
    fixed['lines'][0]['line_total'] = 1.79
    r = client.put(f'/api/receipts/{rid}', json=fixed).json()
    assert r['status'] == 'done' and r['verified'] and r['validation']['ok']
    worker.drain()
    # next receipt of the same chain gets the corrected one as example (leave-one-out: not its own upload)
    fakes.receipt = copy.deepcopy(RECEIPT)
    fakes.receipt['tse']['transaction_number'] = '209075'
    fakes.receipt['time'] = '18:00'
    upload_files(client, jpeg(7))
    worker.drain()
    assert fakes.examples_seen[-1] == [rid]
    client.post(f"/api/uploads/{up['id']}/reprocess")
    worker.drain()
    assert fakes.examples_seen[-1] == []


def test_user_product_assignment_becomes_alias(client, fakes):
    up = upload_files(client, jpeg(8))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    item = client.get(f'/api/receipts/{rid}').json()['items'][0]
    res = client.put(f"/api/items/{item['id']}/product",
                     json={'product_name': 'Kakaogetränk', 'category_id': 'food.dairy.milk_drinks'}).json()
    assert res['name'] == 'Kakaogetränk'
    item = client.get(f'/api/receipts/{rid}').json()['items'][0]
    assert item['match_source'] == 'user' and item['product']['name'] == 'Kakaogetränk'
    # a new receipt with the same raw text matches via the alias, no LLM call
    fakes.receipt['tse']['transaction_number'] = '1'
    fakes.receipt['time'] = '09:00'
    up2 = upload_files(client, jpeg(9))
    worker.drain()
    rid2 = client.get(f"/api/uploads/{up2['id']}").json()['receipts'][0]['id']
    item2 = client.get(f'/api/receipts/{rid2}').json()['items'][0]
    assert item2['product']['name'] == 'Kakaogetränk'
    assert item2['match_source'] == 'alias_check' and item2['needs_review']   # 'Kakao' -> 'Kakaogetränk' is no typo
    hist = client.get(f"/api/products/{res['product_id']}").json()['history']
    assert len(hist) == 2 and hist[0]['list_price'] == 1.79 and hist[0]['paid_price'] == 1.25
    listed = {p['name']: p for p in client.get('/api/products').json()}['Kakaogetränk']
    assert listed['purchases'] == 2 and listed['spent'] == 2.5 and listed['category_id'] == 'food.dairy.milk_drinks'
    assert hist[0]['amount'] == 1.0 and hist[0]['amount_unit'] == 'l'


def test_stats_and_drilldown(client, fakes):
    upload_files(client, jpeg(10))
    worker.drain()
    ov = client.get('/api/stats/overview').json()
    assert ov['total'] == 1.5 and ov['by_month'] == [{'month': '2026-12', 'total': 1.5}]
    assert ov['discounts']['saved'] == 0.54
    top = {c['id']: c for c in client.get('/api/stats/categories').json()}
    assert top['food.dairy']['total'] == 1.25 and top['_deposit']['total'] == 0.25
    lvl2 = client.get('/api/stats/categories', params={'parent': 'food.dairy'}).json()
    assert lvl2[0]['id'] == 'food.dairy.milk_drinks'
    prods = client.get('/api/stats/category-items', params={'category_id': 'food.dairy'}).json()
    assert prods[0]['name'] == 'Kakao'


def test_manual_receipt_and_unsupported_upload(client, fakes):
    data = copy.deepcopy(RECEIPT)
    data['tse'] = {'till_serial': None, 'transaction_number': None, 'signature_counter': None, 'start': None}
    data['date'] = '2026-11-02'
    r = client.post('/api/receipts', json=data).json()
    assert r['source'] == 'manual' and r['verified'] and r['status'] == 'done'
    bad = client.post('/api/uploads', files=[('files', ('x.txt', b'hello', 'text/plain'))])
    assert bad.status_code == 400


def test_taxonomy_sync_is_idempotent(db):
    from app import taxonomy
    from app.config import get_settings
    res = taxonomy.sync(db, get_settings().taxonomy_file)
    assert res['created'] == 0 and res['updated'] == 0 and res['nodes'] > 100


def _no_date_receipt(client, fakes, color):
    fakes.receipt['date'] = None
    up = upload_files(client, jpeg(color))
    worker.drain()
    r = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]
    assert r['status'] == 'needs_review' and r['review_reasons'][0]['check'] == 'date_present'
    return r


def test_missing_date_is_entered_by_the_user(client, fakes):
    r = _no_date_receipt(client, fakes, 11)
    r = client.post(f"/api/receipts/{r['id']}/date", json={'date': '2026-11-30'}).json()
    assert (r['date'], r['date_source'], r['status']) == ('2026-11-30', 'user', 'done')


def test_skipped_date_falls_back_to_upload_date(client, fakes):
    r = _no_date_receipt(client, fakes, 12)
    r = client.post(f"/api/receipts/{r['id']}/date", json={'date': None}).json()
    assert (r['date'], r['date_source'], r['status']) == (r['upload_date'], 'fallback', 'done')


def test_quantities_and_price_per_unit(client, fakes):
    up = upload_files(client, jpeg(13))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    kakao = client.get(f'/api/receipts/{rid}').json()['items'][0]          # 'Kakao 1L', paid 1.25
    assert (kakao['pack_size'], kakao['pack_unit'], kakao['pack_source']) == (1.0, 'l', 'text')
    assert (kakao['amount'], kakao['amount_unit'], kakao['unit_price_normalized']) == (1.0, 'l', 1.25)
    # the user says it was a 0.5 l pack: price per litre doubles and the size is remembered
    r = client.put(f"/api/items/{kakao['id']}/pack", json={'size': 500, 'unit': 'ml'}).json()
    kakao = r['items'][0]
    assert (kakao['amount'], kakao['unit_price_normalized'], kakao['pack_source']) == (0.5, 2.5, 'user')
    fakes.receipt['tse']['transaction_number'] = '77'
    fakes.receipt['time'] = '07:00'
    up2 = upload_files(client, jpeg(14))
    worker.drain()
    rid2 = client.get(f"/api/uploads/{up2['id']}").json()['receipts'][0]['id']
    again = client.get(f'/api/receipts/{rid2}').json()['items'][0]
    assert (again['amount'], again['pack_source']) == (0.5, 'user')
    hist = client.get(f"/api/products/{again['product']['id']}").json()
    assert hist['totals'] == [{'unit': 'l', 'amount': 1.0, 'spent': 2.5, 'purchases': 2, 'avg_price': 2.5}]
    assert client.put(f"/api/items/{kakao['id']}/pack", json={'size': 1, 'unit': 'bags'}).status_code == 400


def test_draft_validation_points_at_problems_and_saves_nothing(client, fakes):
    up = upload_files(client, jpeg(15))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    r = client.get(f'/api/receipts/{rid}').json()
    draft = copy.deepcopy(r['json'])
    draft['lines'][0]['line_total'] = 9.99
    v = client.post(f"/api/receipts/{r['id']}/validate", json=draft).json()
    failing = {c['check']: c for c in v['checks'] if c['status'] == 'fail'}
    assert failing['ocr_crosscheck']['lines'] == [0] and 'sum' in failing
    assert client.get(f"/api/receipts/{r['id']}").json()['json'] == r['json']


def _unsure_receipt(client, fakes, color):
    fakes.receipt['lines'][0]['raw_text'] = 'Weihenst. Kak. 1L'          # fake LLM is unsure without 'Kakao'
    return upload_receipt(client, jpeg(color))['id']


def test_unsure_product_puts_its_receipt_into_the_single_review_queue(client, fakes):
    rid = _unsure_receipt(client, fakes, 16)
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'needs_review' and {'kind': 'products', 'count': 1} in r['review_reasons']
    queue = client.get('/api/review').json()
    assert [x['id'] for x in queue['receipts']] == [rid] and 'items' not in queue
    item = r['items'][0]
    client.put(f"/api/items/{item['id']}/product", json={'product_name': 'Kakao', 'category_id': 'food.dairy.milk_drinks'})
    assert client.get(f'/api/receipts/{rid}').json()['status'] == 'done'


def test_confirming_a_receipt_confirms_its_products(client, fakes):
    rid = _unsure_receipt(client, fakes, 17)
    r = client.put(f'/api/receipts/{rid}', json=client.get(f'/api/receipts/{rid}').json()['json']).json()
    assert r['status'] == 'done' and not any(i['needs_review'] for i in r['items'])
    worker.drain()                                                  # re-matching keeps the confirmation
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'done' and r['items'][0]['match_source'] == 'user'


def test_vat_mismatch_alone_never_asks_the_user(client, fakes):
    fakes.receipt['vat'][0]['gross'] = 9.99
    up = upload_files(client, jpeg(18))
    worker.drain()
    r = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]
    checks = {c['check']: c['status'] for c in client.get(f"/api/receipts/{r['id']}").json()['validation']['checks']}
    assert checks['vat_per_rate'] == 'fail' and r['status'] == 'done' and r['review_reasons'] == []


def test_matching_explores_the_catalog_and_reuses_existing_products(client, fakes, monkeypatch):
    seen = []
    monkeypatch.setattr(matching.llm, 'respond', explorer(seen=seen))
    upload_files(client, jpeg(19))
    worker.drain()
    fakes.receipt['tse']['transaction_number'] = '2'
    fakes.receipt['lines'][0]['raw_text'] = 'Weihenst. Kakao Vanille 1L'          # new text, same generic product
    up = upload_files(client, jpeg(20))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    prompt = seen[1][0].split('Top-level categories')[1]
    assert 'food.dairy: ' in prompt and 'food.dairy.milk_drinks' not in prompt     # one level, not the whole tree
    assert re.search(r'0: #\d+ Kakao - Molkereiprodukte', prompt)                   # fuzzy candidate for the line
    dbg = client.get(f'/api/receipts/{rid}/debug').json()['runs'][0]['trace']['matching']
    assert dbg['reused'] == ['Kakao'] and dbg['new'] == []
    assert dbg['explored'] == [{'tool': 'search', 'query': 'Weihenst. Kakao Vanille 1L'}] and dbg['usage']['rounds'] == 2
    assert [p['name'] for p in client.get('/api/products').json()] == ['Kakao']


def test_products_can_be_renamed_moved_and_merged(client, fakes):
    upload_files(client, jpeg(21))
    worker.drain()
    kakao = client.get('/api/products').json()[0]
    res = client.put(f"/api/products/{kakao['id']}", json={'name': 'Kakaodrink', 'category_id': 'drinks.soft'}).json()
    assert res == {'id': kakao['id'], 'name': 'Kakaodrink', 'category_id': 'drinks.soft', 'merged': False}
    other = client.put('/api/items/0/product', json={'product_name': 'x'})              # unknown item -> 404
    assert other.status_code == 404
    fakes.receipt['tse']['transaction_number'] = '3'
    fakes.receipt['lines'][0]['raw_text'] = 'Schoko Milch 0,5L'
    up = upload_files(client, jpeg(22))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    item = client.get(f'/api/receipts/{rid}').json()['items'][0]
    second = client.put(f"/api/items/{item['id']}/product", json={'product_name': 'Schokomilch'}).json()
    merged = client.put(f"/api/products/{second['product_id']}", json={'name': 'kakaodrink'}).json()
    assert merged['merged'] and merged['id'] == kakao['id']
    assert client.get(f'/api/receipts/{rid}').json()['items'][0]['product']['name'] == 'Kakaodrink'
    assert {p['name']: p['purchases'] for p in client.get('/api/products').json()}['Kakaodrink'] == 2
    assert client.put(f"/api/products/{kakao['id']}", json={'name': ' '}).status_code == 400
    assert client.put(f"/api/products/{kakao['id']}", json={'category_id': 'nope'}).status_code == 400
    assert client.put(f"/api/products/{kakao['id']}", json={'category_id': 'household'}).status_code == 400


def test_retired_categories_hand_their_products_to_the_replacement(db):
    from app import matching, taxonomy
    from app.config import get_settings
    from app.models import Category
    db.add(Category(id='household.consumables', name='Haushaltsverbrauch', parent_id='household', synonyms=[], active=True))
    p = matching.get_or_create_product(db, 'Müllbeutel', 'household.consumables', 'pcs', 'llm')
    db.commit()
    taxonomy.sync(db, get_settings().taxonomy_file)
    db.refresh(p)
    assert p.category_id == 'household.bags_foil' and 'household.consumables' not in taxonomy.paths(db)


def test_every_category_that_takes_products_is_at_least_two_levels_deep(db):
    from app import taxonomy
    leaves = taxonomy.leaves(db)
    assert leaves and all(' › ' in path for path in leaves.values())
    assert 'household' not in leaves and 'eating_out' not in leaves


def test_recategorize_refiles_unconfirmed_products_into_leaves_only(db, monkeypatch):
    from app.config import get_settings
    auto = matching.get_or_create_product(db, 'Hähnchenbrust', 'food.meat.fresh', 'kg', 'llm')
    stuck = matching.get_or_create_product(db, 'Metzgerware', 'food.meat', 'kg', 'user')   # confirmed but non-leaf
    mine = matching.get_or_create_product(db, 'Kalbskotelett', 'food.meat.fresh', 'kg', 'user')
    db.commit()
    sent = []

    def fake(settings, *, instructions, content, schema, name, model=None):
        sent.append(content[0]['text'])
        enum = schema['properties']['items']['items']['properties']['category']['enum']
        assert 'food.meat' not in enum and 'food.meat.poultry' in enum
        return {'items': [{'id': auto.id, 'category': 'food.meat.poultry'}, {'id': stuck.id, 'category': 'food.meat.sausage'}]}, {}

    monkeypatch.setattr(matching.llm, 'structured', fake)
    changes = matching.recategorize(db, get_settings())
    assert sorted(changes) == [('Hähnchenbrust', 'food.meat.fresh', 'food.meat.poultry'), ('Metzgerware', 'food.meat', 'food.meat.sausage')]
    assert 'Kalbskotelett' not in sent[0] and mine.category_id == 'food.meat.fresh'


def test_user_can_create_and_delete_products_but_not_ones_with_purchases(client, fakes):
    made = client.post('/api/products', json={'name': ' Skyr ', 'category_id': 'food.dairy.yogurt'}).json()
    assert made['name'] == 'Skyr' and made['category_id'] == 'food.dairy.yogurt'
    again = client.post('/api/products', json={'name': 'skyr', 'category_id': 'food.dairy.yogurt'}).json()
    assert again['id'] == made['id']
    listed = {p['name']: p for p in client.get('/api/products').json()}['Skyr']
    assert listed['purchases'] == 0 and listed['confirmed']
    assert client.post('/api/products', json={'name': 'X', 'category_id': 'food.dairy'}).status_code == 400
    assert client.post('/api/products', json={'name': ' ', 'category_id': 'food.dairy.yogurt'}).status_code == 400
    assert client.delete(f"/api/products/{made['id']}").json() == {'deleted': made['id']}
    assert 'Skyr' not in [p['name'] for p in client.get('/api/products').json()]
    upload_files(client, jpeg(23))
    worker.drain()
    used = client.get('/api/products').json()[0]
    assert client.delete(f"/api/products/{used['id']}").status_code == 409


def test_taxonomy_file_has_no_stray_keys_from_commas_in_names():
    import yaml
    from app.config import get_settings

    def walk(nodes):
        for n in nodes or []:
            assert set(n) <= {'id', 'name', 'synonyms', 'children', 'replaces'}, f'{n["id"]}: quote names that contain commas'
            walk(n.get('children'))

    walk(yaml.safe_load(get_settings().taxonomy_file.read_text(encoding='utf-8')))


def test_llm_can_create_a_new_product_next_to_reusing_existing_ones(client, fakes, monkeypatch):
    upload_files(client, jpeg(24))
    worker.drain()
    made = []

    def fake(settings, *, instructions, content, schema, name, model=None):
        assert 'CREATE a new product' in instructions
        lines = content[0]['text'].split('Lines:\n')[1].splitlines()
        made.append(len(lines))
        return {'items': [{'index': i, 'product_id': None, 'product': 'Räuchertofu', 'category': 'food.dairy.plant_based',
                           'base_unit': 'kg', 'confidence': 0.95, 'pack_size': None, 'pack_unit': None}
                          for i in range(len(lines))]}, {}

    monkeypatch.setattr(matching.llm, 'respond', explorer(fake))
    fakes.receipt['tse']['transaction_number'] = '9'
    fakes.receipt['lines'][0]['raw_text'] = 'Taifun Rauchtofu 200g'
    up = upload_files(client, jpeg(25))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    trace = client.get(f'/api/receipts/{rid}/debug').json()['runs'][0]['trace']['matching']
    assert trace['new'] == ['Räuchertofu'] and trace['reused'] == []
    assert 'Räuchertofu' in [p['name'] for p in client.get('/api/products').json()]


def _csv_rows(res):
    import csv as csv_module
    assert res.status_code == 200 and 'attachment' in res.headers['content-disposition']
    text = res.content.decode('utf-8-sig')
    return list(csv_module.reader(text.splitlines(), delimiter=';'))


def test_csv_export_levels_use_german_excel_format_and_the_stats_counting_rules(client, fakes):
    upload_files(client, jpeg(26))
    worker.drain()
    items = _csv_rows(client.get('/api/export/items'))
    assert items[0][:5] == ['Datum', 'Markt', 'Artikel (wie gedruckt)', 'Produkt', 'Kategorie']
    kakao = next(r for r in items[1:] if r[3] == 'Kakao')
    assert kakao[4] == 'Molkereiprodukte & Eier › Milchgetränke & Kakao' and kakao[9] == '1,79' and kakao[10] == '1,25'
    assert any(r[4] == 'Pfand (Saldo)' for r in items[1:])
    receipts = _csv_rows(client.get('/api/export/receipts'))
    assert receipts[1][2] == '1,50' and receipts[1][3] == '2'
    products = _csv_rows(client.get('/api/export/products'))
    assert products[1][0] == 'Kakao' and products[1][3] == '1,25' and products[1][5] == 'l'
    cats = {r[0]: r for r in _csv_rows(client.get('/api/export/categories'))[1:]}
    assert cats['Pfand (Saldo)'][2] == '0,25'
    assert len(_csv_rows(client.get('/api/export/items', params={'date_from': '2030-01-01'}))) == 1       # header only
    assert client.get('/api/export/everything').status_code == 422


def test_insights_find_the_cheaper_store_rhythm_and_new_products(client, fakes):
    purchases = [('2026-11-01', 'Netto Marken-Discount', 1.00), ('2026-11-08', 'Netto Marken-Discount', 1.00),
                 ('2026-11-15', 'Lidl', 1.50), ('2026-11-22', 'Lidl', 1.60)]
    for n, (day, store, price) in enumerate(purchases):
        fakes.chain = store.split()[0].lower()
        fakes.receipt.update(date=day, store_chain=store, total=price)
        fakes.receipt['tse']['transaction_number'] = str(100 + n)
        fakes.receipt['lines'][0].update(line_total=price, discounts=[])
        upload_files(client, jpeg(40 + n))
        worker.drain()
    res = client.get('/api/stats/insights', params={'date_from': '2026-11-01', 'date_to': '2026-11-30'}).json()
    cmp = res['store_compare'][0]
    assert cmp['name'] == 'Kakao' and cmp['cheapest'] == 'Netto' and cmp['saving'] == 1.1
    assert res['basket']['receipts'] == 4 and res['basket']['biggest']['total'] == 1.6
    assert sum(d['receipts'] for d in res['weekdays']) == 4 and res['weekdays'][6]['receipts'] == 4      # all four are Sundays
    assert res['new_products']['count'] == 1 and res['new_products']['top'][0]['name'] == 'Kakao'
    assert client.get('/api/stats/insights', params={'date_from': '2030-01-01'}).json()['basket']['receipts'] == 0


def test_upload_stage_runs_from_queue_through_matching(client, fakes):
    up = upload_files(client, jpeg(31))
    assert up['stage'] == 'queued' and up['queue_position'] == 1
    active = client.get('/api/uploads/active').json()
    assert [u['id'] for u in active['running']] == [up['id']]
    worker.drain(max_jobs=1)                                       # extract only
    mid = client.get(f"/api/uploads/{up['id']}").json()
    assert mid['stage'] == 'matching' and mid['receipts'][0]['matching']
    worker.drain()
    done = client.get(f"/api/uploads/{up['id']}").json()
    assert done['stage'] == 'done' and not done['receipts'][0]['matching']
    active = client.get('/api/uploads/active').json()
    assert active['running'] == [] and active['finished'][0]['id'] == up['id']
    assert sum(active['recent'].values()) == 1


def test_uploads_and_manual_receipts_remember_who_added_them(client, fakes):
    from app import auth
    client.app.dependency_overrides[auth.require_user] = lambda: {'sub': 'u1', 'name': 'Alex', 'email': 'a@x'}
    try:
        up = upload_files(client, jpeg(41))
        assert up['added_by'] == {'sub': 'u1', 'name': 'Alex'}
        worker.drain()
        rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
        assert client.get(f'/api/receipts/{rid}').json()['added_by']['name'] == 'Alex'
        data = copy.deepcopy(RECEIPT)
        data['tse'] = {'till_serial': None, 'transaction_number': None, 'signature_counter': None, 'start': None}
        assert client.post('/api/receipts', json=data).json()['added_by']['sub'] == 'u1'
        assert len(client.get('/api/receipts', params={'added_by': 'u1'}).json()) == 2
        assert client.get('/api/receipts', params={'added_by': 'someone-else'}).json() == []
    finally:
        client.app.dependency_overrides.clear()


def test_pdf_pages_are_rendered_as_images_with_a_thumbnail(client, fakes):
    buf = io.BytesIO()
    Image.new('RGB', (300, 600), 'white').save(buf, 'PDF')
    up = client.post('/api/uploads', files=[('files', ('bon.pdf', buf.getvalue(), 'application/pdf'))]).json()
    doc = up['documents'][0]
    assert doc['page_urls'] == [f"/api/documents/{doc['id']}/page/1"]
    page = client.get(doc['page_urls'][0])
    assert page.status_code == 200 and page.headers['content-type'] == 'image/png'
    assert client.get(f"/api/documents/{doc['id']}/page/2").status_code == 404
    assert client.get(f"/api/documents/{doc['id']}/thumb").headers['content-type'] == 'image/jpeg'
    assert 'inline' in client.get(doc['url']).headers['content-disposition']
