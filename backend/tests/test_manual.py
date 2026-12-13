"""Manual receipts: the user picks products and categories directly; only free-text lines go to the LLM."""
from app import matching, worker


def _line(text, total, **extra):
    return {'raw_text': text, 'type': 'product', 'quantity': 1, 'unit_price': total, 'line_total': total,
            'discounts': [], **extra}


def _receipt(lines, **extra):
    return {'store_chain': 'Hofladen', 'date': '2026-12-12', 'total': sum(l['line_total'] for l in lines),
            'lines': lines, 'receipt_adjustments': [], **extra}


def test_picked_products_are_assigned_and_only_free_text_is_matched(client, fakes, db):
    milk = matching.get_or_create_product(db, 'Vollmilch', 'food.dairy.milk', 'l', 'user')
    db.commit()
    r = client.post('/api/receipts', json=_receipt([
        _line('Vollmilch', 1.19, product_id=milk.id),
        _line('Bergkäse', 4.50, category_id='food.dairy.cheese'),
        _line('Weihenst. Kakao Vanille 1L', 1.49),
        {'raw_text': 'Pfand', 'type': 'deposit', 'quantity': 1, 'unit_price': 0.25, 'line_total': 0.25, 'discounts': []},
    ])).json()
    milk_line, cheese, kakao, deposit = r['items']
    assert milk_line['product']['id'] == milk.id and milk_line['match_source'] == 'user'
    assert cheese['product']['name'] == 'Bergkäse' and cheese['product']['category_id'] == 'food.dairy.cheese'
    assert cheese['match_source'] == 'user' and kakao['product'] is None
    assert worker.drain() == 1
    r = client.get(f"/api/receipts/{r['id']}").json()
    assert r['items'][2]['product']['name'] == 'Kakao' and r['items'][2]['match_source'] == 'llm'
    assert r['items'][0]['product']['id'] == milk.id and r['items'][1]['match_source'] == 'user'
    assert r['total'] == 7.43 and r['status'] == 'done'


def test_manual_receipt_files_the_store_under_the_picked_market(client, fakes):
    market = client.post('/api/receipts', json=_receipt([_line('Äpfel', 2.0, category_id='food.produce.fruit')])).json()
    mid = market['store']['market_id']
    r = client.post('/api/receipts', json=_receipt([_line('Birnen', 2.0)], store_chain='Hofladen Müller',
                                                   market_id=mid)).json()
    assert r['store']['market_id'] == mid


def test_manual_receipt_refuses_unknown_products_and_group_categories(client, fakes):
    assert client.post('/api/receipts', json=_receipt([_line('X', 1.0, product_id=999999)])).status_code == 400
    assert client.post('/api/receipts', json=_receipt([_line('X', 1.0, category_id='food.dairy')])).status_code == 400
