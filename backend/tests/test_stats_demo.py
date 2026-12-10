from datetime import date

from app import demo
from app.models import Receipt

TODAY = date(2026, 12, 9)
RANGE = {'date_from': '2026-11-01', 'date_to': '2026-12-09'}


def _sum(rows):
    return round(sum(r['total'] for r in rows), 2)


def test_demo_data_feeds_all_stats_consistently(client, db):
    db.add(Receipt(source='manual', status='done', purchase_date=TODAY, total=5))
    db.commit()
    assert demo.generate(db, weeks=6, today=TODAY) > 10
    total = client.get('/api/stats/overview', params=RANGE).json()['total']
    for by in ('none', 'store'):
        rows = client.get('/api/stats/timeseries', params={**RANGE, 'by': by}).json()
        assert _sum(rows) == total
        assert all(RANGE['date_from'] <= r['bucket'] <= RANGE['date_to'] for r in rows)
    by_cat = client.get('/api/stats/timeseries', params={**RANGE, 'by': 'category', 'granularity': 'week'}).json()
    assert _sum(by_cat) == _sum(client.get('/api/stats/categories', params=RANGE).json())
    assert {r['bucket'] for r in by_cat} <= {'2026-10-26', '2026-11-02', '2026-11-09', '2026-11-16', '2026-11-23',
                                              '2026-11-30', '2026-12-07'}   # weeks start on Monday
    top = client.get('/api/stats/category-items', params=RANGE).json()
    assert top and top == sorted(top, key=lambda p: -p['total'])

    assert demo.clear(db) > 10
    assert client.get('/api/stats/overview', params=RANGE).json()['total'] == 5.0


def test_timeseries_rejects_unknown_granularity(client):
    assert client.get('/api/stats/timeseries', params={'granularity': 'hour'}).status_code == 422


def test_timeseries_splits_by_the_chosen_categories_only(client, db):
    demo.generate(db, weeks=6, today=TODAY)
    produce = {c['id']: c['total'] for c in client.get('/api/stats/categories', params={**RANGE, 'parent': 'food.produce'}).json()}
    rows = client.get('/api/stats/timeseries', params={**RANGE, 'by': 'category',
                                                        'categories': ['food.produce', 'food.produce.fruit']}).json()
    assert {r['key'] for r in rows} == {'food.produce', 'food.produce.fruit'}
    assert _sum(r for r in rows if r['key'] == 'food.produce.fruit') == produce['food.produce.fruit']
    assert _sum(rows) == round(sum(produce.values()), 2)
    demo.clear(db)


def test_demo_products_sit_in_existing_leaves(db):
    from app import taxonomy
    leaves = taxonomy.leaves(db)
    assert [a[2] for a in demo.CATALOGUE if a[2] not in leaves] == []
