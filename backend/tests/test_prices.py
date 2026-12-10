"""Price history of a selection: normal price before discounts, after discounts, per store."""
from app import worker
from tests.test_flow import _jpeg, _upload, fakes  # noqa: F401  (fixture)

RANGE = {'date_from': '2026-11-01', 'date_to': '2026-11-30', 'granularity': 'week'}


def _buy(client, fakes, n, day, chain, store, line):
    fakes.chain = chain
    fakes.receipt.update(date=day, store_chain=store, store_address=f'{store} 1')
    fakes.receipt['tse']['transaction_number'] = str(500 + n)
    fakes.receipt['lines'][0].update(line)
    _upload(client, _jpeg(70 + n))
    worker.drain()


def test_price_history_uses_the_normal_price_and_shows_the_discounted_one(client, fakes):
    _buy(client, fakes, 0, '2026-11-02', 'netto', 'Netto Marken-Discount', {})              # 1,79 − 0,54 sticker
    _buy(client, fakes, 1, '2026-11-10', 'lidl', 'Lidl', {'line_total': 1.40, 'discounts': [
        {'raw_text': 'Aktion', 'amount': -0.20, 'percent': None, 'kind': 'promotion', 'already_included': True, 'source_rows': []}]})
    _buy(client, fakes, 2, '2026-11-11', 'lidl', 'Lidl', {'raw_text': 'Weihenstephan Kakao', 'line_total': 1.00, 'discounts': []})

    res = client.get('/api/stats/prices', params={**RANGE, 'category_id': 'food.dairy'}).json()
    assert res['unit'] == 'l' and res['products'] == 1 and res['skipped'] == 1               # the piece-priced line
    assert res['series'] == [{'bucket': '2026-11-02', 'normal': 1.79, 'paid': 1.25, 'purchases': 1},
                             {'bucket': '2026-11-09', 'normal': 1.6, 'paid': 1.4, 'purchases': 1}]
    assert [(s['store'], s['normal']) for s in res['stores']] == [('Lidl', 1.6), ('Netto Marken-Discount', 1.79)]

    pid = client.get('/api/products', params={'q': 'Kakao'}).json()[0]['id']
    assert client.get('/api/stats/prices', params={**RANGE, 'product_ids': [pid]}).json()['series'] == res['series']
    assert client.get('/api/stats/prices', params={**RANGE, 'category_id': 'food.produce'}).json()['series'] == []
    assert client.get('/api/stats/prices', params=RANGE).json()['products'] == 0
