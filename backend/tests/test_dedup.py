"""Duplicate detection across users: same day (fuzzy) and receipts without a date (user decides)."""
from app import auth, worker
from tests.test_flow import _jpeg, _upload, fakes  # noqa: F401  (fixture)

NO_TSE = {'till_serial': None, 'transaction_number': None, 'signature_counter': None, 'start': None}


def _receipt_of(client, upload, user=None):
    if user:
        client.app.dependency_overrides[auth.require_user] = lambda: user
    try:
        up = _upload(client, upload)
    finally:
        client.app.dependency_overrides.clear()
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    return client.get(f'/api/receipts/{rid}').json()


def test_same_purchase_from_two_users_on_the_same_day_is_flagged(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    first = _receipt_of(client, _jpeg(51), {'sub': 'a', 'name': 'Alex'})
    second = _receipt_of(client, _jpeg(52), {'sub': 'b', 'name': 'Bea'})
    assert second['duplicate_level'] == 'fuzzy' and second['duplicate_of']['id'] == first['id']
    assert second['duplicate_of']['added_by']['name'] == 'Alex' and second['status'] == 'needs_review'


def test_receipt_without_date_offers_candidates_from_any_day(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    dated = _receipt_of(client, _jpeg(53))
    fakes.receipt['date'] = None
    undated = _receipt_of(client, _jpeg(54))
    reason = next(x for x in undated['review_reasons'] if x['kind'] == 'duplicate')
    assert reason['level'] == 'nodate' and reason['candidates'] == [dated['id']]
    assert [c['id'] for c in undated['duplicate_candidates']] == [dated['id']]
    bad = client.post(f"/api/receipts/{undated['id']}/duplicate", json={'resolution': 'same_purchase', 'candidate': 999999})
    assert bad.status_code == 400
    r = client.post(f"/api/receipts/{undated['id']}/duplicate",
                    json={'resolution': 'same_purchase', 'candidate': dated['id']}).json()
    assert r['status'] == 'duplicate' and r['duplicate_of']['id'] == dated['id']


def test_not_a_duplicate_sticks_and_entering_the_date_rechecks(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    _receipt_of(client, _jpeg(55))
    fakes.receipt['date'] = None
    undated = _receipt_of(client, _jpeg(56))
    r = client.post(f"/api/receipts/{undated['id']}/duplicate", json={'resolution': 'bought_twice'}).json()
    assert not any(x['kind'] == 'duplicate' for x in r['review_reasons'])
    other = _receipt_of(client, _jpeg(57))        # another undated copy still asks
    assert any(x['kind'] == 'duplicate' and x['level'] == 'nodate' for x in other['review_reasons'])
    r = client.post(f"/api/receipts/{other['id']}/date", json={'date': '2026-12-01'}).json()
    assert r['duplicate_level'] == 'fuzzy'


def test_without_store_the_lines_must_match(client, fakes):
    fakes.receipt['tse'] = NO_TSE
    fakes.receipt['store_chain'] = fakes.receipt['store_address'] = None
    fakes.chain = None
    _receipt_of(client, _jpeg(58))
    fakes.receipt['date'] = None
    same = _receipt_of(client, _jpeg(59))
    assert any(x['kind'] == 'duplicate' for x in same['review_reasons'])
    fakes.receipt['lines'][0]['raw_text'] = 'Ganz anderer Artikel'
    different = _receipt_of(client, _jpeg(60))
    assert not any(x['kind'] == 'duplicate' for x in different['review_reasons'])


def test_confirmed_duplicate_can_be_counted_again(client, fakes):
    first = _receipt_of(client, _jpeg(61))
    second = _receipt_of(client, _jpeg(62))
    assert second['duplicate_level'] == 'tse'
    client.post(f"/api/receipts/{second['id']}/duplicate", json={'resolution': 'same_purchase'})
    assert client.get('/api/stats/overview').json()['receipts'] == 1
    r = client.post(f"/api/receipts/{second['id']}/duplicate", json={'resolution': 'bought_twice'}).json()
    assert r['status'] == 'done' and not r['review_reasons']
    assert client.get('/api/stats/overview').json()['receipts'] == 2
    for rec in (first, second):                    # re-checking either side keeps both counted
        again = client.put(f"/api/receipts/{rec['id']}", json=rec['json']).json()
        assert again['status'] == 'done' and not any(x['kind'] == 'duplicate' for x in again['review_reasons'])
