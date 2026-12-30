import math

from sqlalchemy import func, select

from app import matching
from app.evaluation import extraction, gold, match, metrics, run, tracking
from app.models import Product, ProductAlias, Receipt, ReceiptItem, Store
from tests.fakes import explorer, fake_llm


def test_metrics_follow_the_hand_calculation():
    low, high = metrics.wilson(8, 10)
    assert round(low, 2) == 0.49 and round(high, 2) == 0.94
    assert metrics.share([True, True, False, True])['value'] == 0.75
    assert metrics.mcnemar([True] * 4 + [False] * 6, [True] * 4 + [True] * 6) == 2 * (1 / 64)
    error, table = metrics.calibration([0.9, 0.9, 0.9, 0.9, 0.5], [True, True, True, False, True])
    assert round(error, 2) == round(4 / 5 * abs(0.9 - 0.75) + 1 / 5 * abs(0.5 - 1.0), 2) and [row['n'] for row in table] == [1, 4]
    assert metrics.flip_rate([{'a': 1, 'b': 2}, {'a': 1, 'b': 3}]) == 0.5
    assert metrics.mean_sd([1.0, 3.0]) == (2.0, math.sqrt(2))


def test_a_difference_within_five_points_is_neither_better_nor_worse():
    assert [metrics.verdict(d) for d in (0.051, 0.05, -0.04, 0.0, -0.051, math.nan)] == [1, 0, 0, 0, -1, 0]


def line(text, total, **extra):
    return {'raw_text': text, 'type': 'product', 'quantity': None, 'unit': None, 'unit_price': None, 'line_total': total,
            'vat_code': 'A', 'discounts': [], **extra}


def receipt(lines, total=3.0, date='2026-12-01', adjustments=(), vat=(('A', 3.0),), payment=3.0):
    return {'lines': lines, 'total': total, 'date': date, 'receipt_adjustments': list(adjustments),
            'vat': [{'code': c, 'rate': 7, 'gross': g} for c, g in vat], 'payment_methods': [{'method': 'card', 'amount': payment}]}


def test_a_line_read_alike_scores_everything_and_a_receipt_is_ok_only_without_any_difference():
    truth = receipt([line('Kakao 1L', 1.79), line('Brot', 1.21)])
    assert extraction.score(truth, receipt([line('Brot', 1.21), line('Kakao 1L', 1.79)]))['ok']
    flawed = extraction.score(truth, receipt([line('Kakao 1l', 1.79), line('Brot', 1.21, type='deposit')], date='2026-12-02'))
    wrong_vat = extraction.score(truth, receipt([line('Kakao 1L', 1.79, vat_code='B'), line('Brot', 1.21)], vat=(('A', 1.21), ('B', 1.79))))
    assert not wrong_vat['ok'] and not wrong_vat['lines'][0]['ok'] and not wrong_vat['header']['vat'] and wrong_vat['header']['payment']
    total_line = receipt([line('Kakao 1L', 1.79), line('Brot', 1.21)], vat=(('A', 3.0),))
    total_line['vat'].append({'code': 'Summe', 'rate': None, 'gross': 3.0})
    assert extraction.score(total_line, truth)['header']['vat'], 'a block line without a rate is not a VAT amount'
    assert not flawed['ok'] and not flawed['header']['date'] and flawed['lines'][0]['ok'] and not flawed['lines'][0]['text']
    assert flawed['lines'][1]['matched'] and not flawed['lines'][1]['type']


def test_missing_and_extra_lines_and_discounts_are_counted():
    truth = receipt([line('Kakao', 1.79, discounts=[{'amount': -0.5, 'already_included': False}]), line('Brot', 1.21)])
    pred = receipt([line('Kakao', 1.79), line('Obst', 0.99)])
    s = extraction.score(truth, pred)
    assert [l['matched'] for l in s['lines']] == [True, False] and s['extra_lines'] == 1 and not s['lines'][0]['discounts']
    out = extraction.summarize([s])
    assert out['line_recall'] == 0.5 and out['line_precision'] == 0.5 and out['receipts']['value'] == 0


def test_the_split_is_fixed_and_takes_about_three_tenths_to_test():
    assert gold.split_of(5) == gold.split_of(5)
    assert 20 <= sum(gold.split_of(i) == 'test' for i in range(100)) <= 40


def _confirmed(db, name, texts):
    store = Store(chain='netto', name='Netto')
    db.add(store)
    db.flush()
    r = Receipt(store=store, verified=True)
    db.add(r)
    db.flush()
    for n, text in enumerate(texts):
        db.add(ReceiptItem(receipt_id=r.id, position=n, type='product', raw_text=text, line_total=1))
    db.flush()
    db.refresh(r)
    return r


def _file(db, receipt, text, name, category):
    product = matching.get_or_create_product(db, name, category, 'pcs', 'user')
    item = next(i for i in receipt.items if i.raw_text == text)
    item.product_id, item.match_source = product.id, 'user'
    matching.set_alias(db, text, 'netto', product, 'user', 1.0)
    db.flush()
    return product


def test_the_replay_hides_what_only_this_receipt_taught_and_leaves_the_database_unchanged(db, monkeypatch):
    from app.config import get_settings
    from app.extraction import llm
    own = _confirmed(db, 'a', ['Zorbing Kakao', 'Gemeinsames Brot'])
    other = _confirmed(db, 'b', ['Brot Roggen'])
    kakao = _file(db, own, 'Zorbing Kakao', 'Zorbing Kakao', 'food.dairy.milk_drinks')
    bread = _file(db, own, 'Gemeinsames Brot', 'Brot', 'food.bakery.bread')
    _file(db, other, 'Brot Roggen', 'Brot', 'food.bakery.bread')
    seen = []
    monkeypatch.setattr(llm, 'respond', explorer(fake_llm, seen))
    before = (db.scalar(select(func.count(Product.id))), db.scalar(select(func.count(ProductAlias.id))))
    result = match.replay(db, get_settings(), own.id)
    shown = '\n'.join(text for text, _ in seen)
    assert f'#{kakao.id} Zorbing Kakao' not in shown, 'a product only this receipt used must not be offered'
    assert f'#{bread.id} Brot' in shown or 'Brot' in shown
    assert set(result['items']) == {i.id for i in own.items}
    assert (db.scalar(select(func.count(Product.id))), db.scalar(select(func.count(ProductAlias.id)))) == before
    assert {i.product_id for i in db.get(Receipt, own.id).items} == {kakao.id, bread.id}


def test_a_product_line_scores_at_leaf_parent_and_group_and_names_count_for_new_products():
    parent = {'food': None, 'food.dairy': 'food', 'food.dairy.milk': 'food.dairy', 'food.dairy.eggs': 'food.dairy', 'drinks': None}
    gold_item = {'product_id': 7, 'product': 'Vollmilch', 'category': 'food.dairy.milk'}
    exact = match.score_item(gold_item, {'product_id': 7, 'product': 'Vollmilch', 'category': 'food.dairy.milk'}, parent, {7})
    sibling = match.score_item(gold_item, {'product_id': 9, 'product': 'Eier', 'category': 'food.dairy.eggs'}, parent, {7})
    far = match.score_item(gold_item, {'product_id': 9, 'product': 'Cola', 'category': 'drinks'}, parent, {7})
    named = match.score_item(gold_item, {'product_id': 99, 'product': 'Vollmilch 3%', 'category': 'food.dairy.milk'}, parent, set())
    assert (exact['leaf'], exact['product']) == (True, True) and (sibling['leaf'], sibling['parent'], sibling['root']) == (False, True, True)
    assert (far['parent'], far['root'], far['product']) == (False, False, False) and named['product'] and not match.score_item(gold_item, None, parent, set())['answered']


def test_the_paired_comparison_and_the_flat_metrics_for_mlflow():
    now = {'matching': {'item:1': ['a', 'a'], 'item:2': ['b', 'x'], 'item:3': ['c', 'c']}}
    before = {'matching': {'item:1': ['a', 'x'], 'item:2': ['b', 'x'], 'item:3': ['c', 'c'], 'item:4': ['d', 'd']}}
    out = tracking.compare({'predictions': now}, before)
    assert out['vs_baseline.matching.n'] == 3 and round(out['vs_baseline.matching.accuracy_diff'], 2) == 0.33 and out['vs_baseline.matching.verdict'] == 1
    report = {'tasks': {'matching': {'cases': 4, 'splits': {'dev': {'runs': {'leaf': {'mean': 0.5, 'sd': 0.1}}, 'flip_rate': math.nan,
                                                                    'first_run': {'leaf': 0.5, 'receipts': {'value': 1, 'low': 0.6, 'high': 1.0, 'n': 3}}}}}}}
    flat = tracking.flat_metrics(report)
    assert flat['matching.dev.leaf'] == 0.5 and flat['matching.dev.receipts.low'] == 0.6 and 'matching.dev.flip_rate' not in flat


def test_the_prompt_hash_changes_with_the_prompt_and_the_model(monkeypatch):
    from app.config import Settings
    a = run.prompt_hash(Settings(database_url='x', llm_model='one'))
    assert a == run.prompt_hash(Settings(database_url='x', llm_model='one')) and a != run.prompt_hash(Settings(database_url='x', llm_model='two'))
    monkeypatch.setattr(matching, 'INSTRUCTIONS', matching.INSTRUCTIONS + ' changed')
    assert a != run.prompt_hash(Settings(database_url='x', llm_model='one'))
