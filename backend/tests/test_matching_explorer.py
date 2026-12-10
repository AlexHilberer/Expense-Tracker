from app import matching
from app.models import Product


def _catalog(db):
    kakao = matching.get_or_create_product(db, 'Kakao', 'food.dairy.milk_drinks', 'l', 'llm')
    matching.set_alias(db, 'Weihenst. Kakao 1L', '', kakao, 'llm', 0.9)
    matching.get_or_create_product(db, 'H-Milch 1,5%', 'food.dairy.milk', 'l', 'llm')
    db.flush()
    return kakao


def test_outline_shows_subcategories_with_counts_but_no_products(db):
    _catalog(db)
    explorer = matching.Explorer(db)
    assert 'food.dairy: Molkereiprodukte & Eier - 2 products' in explorer.outline('', levels=1)['tree']
    dairy = explorer.outline('food.dairy')['tree']
    assert 'food.dairy.milk_drinks: Milchgetränke & Kakao (Kakao, Drink, Actimel) - 1 products [leaf]' in dairy
    assert '#' not in dairy and 'error' in explorer.outline('food.nope')


def test_products_opens_one_leaf_and_sends_groups_back_to_outline(db):
    kakao = _catalog(db)
    explorer = matching.Explorer(db)
    assert explorer.products('food.dairy.milk_drinks')['products'] == [f'#{kakao.id} Kakao']
    assert explorer.products('food.dairy.eggs')['products'] == []
    assert 'is a group' in explorer.products('food.dairy')['error'] and 'error' in explorer.products('')


def test_search_finds_products_by_name_and_learned_receipt_text(db):
    kakao = _catalog(db)
    explorer = matching.Explorer(db)
    assert explorer.search('weihenst kakao')['products'][0].startswith(f'#{kakao.id} Kakao - ')
    assert explorer.search('H-Milch')['products'][0].split(' - ')[0].endswith('H-Milch 1,5%')
    assert {c['id'] for c in explorer.search('Kakao')['categories']} == {'food.dairy.milk_drinks'}
    assert 'error' in explorer.search('x')
    assert db.query(Product).count() == 2


def test_assistant_search_is_fuzzy_and_knows_learned_receipt_texts(db):
    from app import assistant
    kakao = _catalog(db)
    found = assistant.Turn(db, {}).search('weihenst kakao')
    assert found['products'][0] == {'id': kakao.id, 'name': 'Kakao', 'category': 'Molkereiprodukte & Eier › Milchgetränke & Kakao'}
