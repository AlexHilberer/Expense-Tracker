"""Market table: one per chain; new stores are filed by sibling, profile or LLM; users rename, merge, move."""
from app import markets, worker
from app.models import Market, Store
from tests.test_flow import _jpeg, _upload, fakes  # noqa: F401  (fixture)

NO_TSE = {'till_serial': None, 'transaction_number': None, 'signature_counter': None, 'start': None}


def _receipt(client, fakes, n, chain, name, address):
    fakes.chain = chain
    fakes.receipt.update(store_chain=name, store_address=address)
    up = _upload(client, _jpeg(80 + n))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    return client.get(f'/api/receipts/{rid}').json()


def _market_trace(client, rid):
    return client.get(f'/api/receipts/{rid}/debug').json()['runs'][0]['trace']['market']


def test_branches_of_a_chain_share_one_market_and_ocr_variants_still_find_duplicates(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    a = _receipt(client, fakes, 0, 'netto', 'Netto Marken-Discount', 'Musterweg 1, Musterstadt')
    assert a['store']['market'] == 'Netto' and _market_trace(client, a['id'])['how'] == 'profile'
    b = _receipt(client, fakes, 1, 'netto', 'NETTO', 'Musterweg 1, Musterstadl')          # OCR variant, same purchase
    assert b['store']['market'] == 'Netto' and _market_trace(client, b['id'])['how'] == 'sibling'
    assert b['store']['id'] != a['store']['id'] and b['duplicate_level'] == 'fuzzy'
    assert [s['store'] for s in client.get('/api/stats/overview').json()['by_store']] == ['Netto']


def test_unknown_chain_is_filed_by_the_llm(client, fakes, monkeypatch):
    fakes.receipt['tse'] = NO_TSE
    lidl = _receipt(client, fakes, 2, 'lidl', 'LIDL', 'Bahnhofstr. 1')
    fakes.receipt['total'] = 9.99
    new = _receipt(client, fakes, 3, None, 'Bäckerei Sonnenschein', 'Markt 2')
    assert new['store']['market'] == 'Bäckerei Sonnenschein' and _market_trace(client, new['id'])['how'] == 'llm_new'
    monkeypatch.setattr(markets.llm, 'structured', lambda *a, **k: ({'market_id': lidl['store']['market_id'], 'new_name': None}, {}))
    fakes.receipt['total'] = 8.88
    known = _receipt(client, fakes, 4, None, 'Lidl Dienstleistung', 'Am See 3')
    assert known['store']['market'] == 'Lidl' and _market_trace(client, known['id']) == {'how': 'llm', 'market': 'Lidl'}


def test_rename_merges_moves_and_deletes(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    a = _receipt(client, fakes, 5, None, 'Netto', 'Weg 1')              # chain not detected: the fake LLM names it as printed
    fakes.receipt['total'] = 2.22
    b = _receipt(client, fakes, 6, None, 'Marken-Discount', 'Weg 2')
    assert a['store']['market'] == 'Netto' and b['store']['market'] == 'Marken-Discount'
    merged = client.put(f"/api/markets/{b['store']['market_id']}", json={'name': 'netto'}).json()
    assert merged == {'id': a['store']['market_id'], 'name': 'Netto', 'merged': True}
    rows = client.get('/api/markets').json()
    assert [(m['name'], m['receipts'], len(m['stores'])) for m in rows] == [('Netto', 2, 2)]
    assert client.delete(f"/api/markets/{a['store']['market_id']}").status_code == 400            # still has stores
    moved = client.put(f"/api/stores/{b['store']['id']}/market", json={'name': 'Netto City'}).json()
    assert moved['name'] == 'Netto City'
    assert client.put(f"/api/markets/{moved['id']}", json={'name': 'Netto Stadt'}).json()['merged'] is False
    assert client.put(f"/api/stores/{b['store']['id']}/market", json={'market_id': a['store']['market_id']}).status_code == 200
    assert client.delete(f"/api/markets/{moved['id']}").json() == {'deleted': moved['id']}
    assert client.put(f"/api/stores/{b['store']['id']}/market", json={}).status_code == 400


def test_backfill_files_old_stores_without_the_llm(db):
    db.add_all([Store(chain='lidl', name='LIDL', address='A'), Store(chain='lidl', name='Lidl', address='B'),
                Store(chain=None, name='Hofladen', address=None)])
    db.commit()
    assert markets.backfill(db) == 3 and markets.backfill(db) == 0
    assert sorted(m.name for m in db.query(Market)) == ['Hofladen', 'Lidl']
