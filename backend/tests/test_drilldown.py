"""Receipts behind a market or category bar: same counting rules as the stats, with the category's share."""
from tests.test_manual import _line, _receipt


def _post(client, store, date, *lines):
    return client.post('/api/receipts', json=_receipt(list(lines), store_chain=store, date=date)).json()


def test_receipts_of_a_market_and_of_a_category_subtree_in_a_period(client, fakes):
    a = _post(client, 'Hofladen', '2026-12-08', _line('Gouda', 3.0, category_id='food.dairy.cheese'),
              _line('Äpfel', 2.0, category_id='food.produce.fruit'))
    b = _post(client, 'Hofladen', '2026-11-20', _line('Emmentaler', 4.0, category_id='food.dairy.cheese'))
    c = _post(client, 'Bäckerei Korn', '2026-12-09', _line('Vollmilch', 1.0, category_id='food.dairy.milk'))
    december = {'date_from': '2026-12-01', 'date_to': '2026-12-31'}

    market = a['store']['market_id']
    by_market = client.get('/api/receipts', params={'market_id': market, **december}).json()
    assert [r['id'] for r in by_market] == [a['id']]
    assert {s['store']: s['market_id'] for s in client.get('/api/stats/overview', params=december).json()['by_store']} \
        == {'Hofladen': market, 'Bäckerei Korn': c['store']['market_id']}

    dairy = client.get('/api/receipts', params={'category_id': 'food.dairy', **december}).json()
    assert {r['id']: r['category_total'] for r in dairy} == {a['id']: 3.0, c['id']: 1.0}
    cheese = client.get('/api/receipts', params={'category_id': 'food.dairy.cheese'}).json()
    assert {r['id'] for r in cheese} == {a['id'], b['id']}
    assert 'category_total' not in client.get('/api/receipts').json()[0]
