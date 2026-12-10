"""Big renames keep their learned receipt texts under review on every later match; typo fixes don't."""
import pytest

from app import matching, worker
from tests.test_flow import _jpeg, _upload, fakes  # noqa: F401  (fixture reuse)


@pytest.mark.parametrize('old,new,big', [('Kakoa', 'Kakao', False), ('Spagetti', 'Spaghetti', False),
                                         ('Babybrei', 'Kürbispüree', True), ('Bio-Eier', 'Eier', True),
                                         (None, 'Kakao', False)])
def test_big_change(old, new, big):
    assert matching.big_change(old, new) is big


def _next_receipt(client, fakes, n):
    fakes.receipt['tse']['transaction_number'] = str(5000 + n)          # a new purchase, not a duplicate
    fakes.receipt['date'] = f'2026-11-{10 + n}'
    up = _upload(client, _jpeg(60 + n))
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    return rid, next(i for i in client.get(f'/api/receipts/{rid}').json()['items'] if i['type'] == 'product')


def test_big_reassignment_is_reviewed_every_time(client, fakes):
    rid, item = _next_receipt(client, fakes, 0)
    assert item['product']['name'] == 'Kakao'
    client.put(f"/api/items/{item['id']}/product", json={'product_name': 'Kürbispüree', 'category_id': 'food.dairy.desserts'})
    for n in (1, 2):                                                        # confirming one doesn't end the check
        rid, item = _next_receipt(client, fakes, n)
        assert item['product']['name'] == 'Kürbispüree'
        assert item['needs_review'] and item['match_source'] == 'alias_check'
        assert client.get(f'/api/receipts/{rid}').json()['status'] == 'needs_review'
        assert client.post(f'/api/receipts/{rid}/confirm').status_code == 200
        assert client.get(f'/api/receipts/{rid}').json()['status'] != 'needs_review'


def test_typo_fix_is_learned_without_review(client, fakes):
    rid, item = _next_receipt(client, fakes, 0)
    client.put(f"/api/items/{item['id']}/product", json={'product_name': 'Kakaoo', 'category_id': 'food.dairy.milk_drinks'})
    rid, item = _next_receipt(client, fakes, 1)
    assert item['product']['name'] == 'Kakaoo' and not item['needs_review'] and item['match_source'] == 'alias'


def test_big_product_rename_flags_its_texts(client, fakes):
    rid, item = _next_receipt(client, fakes, 0)
    client.post(f'/api/receipts/{rid}/confirm')
    pid = item['product']['id']
    assert client.put(f'/api/products/{pid}', json={'name': 'Kakaos'}).status_code == 200   # typo-sized: no review
    rid, item = _next_receipt(client, fakes, 1)
    assert not item['needs_review']
    assert client.put(f'/api/products/{pid}', json={'name': 'Trinkschokolade'}).status_code == 200
    rid, item = _next_receipt(client, fakes, 2)
    assert item['product']['name'] == 'Trinkschokolade' and item['match_source'] == 'alias_check' and item['needs_review']
