from app import matching
from app.models import Product


def _catalog(db):
    kakao = matching.get_or_create_product(db, 'Kakao', 'food.dairy.milk_drinks', 'l', 'llm')
    matching.set_alias(db, 'Weihenst. Kakao 1L', '', kakao, 'llm', 0.9)
    matching.get_or_create_product(db, 'H-Milch 1,5%', 'food.dairy.milk', 'l', 'llm')
    db.flush()
    return kakao


def test_browse_shows_the_whole_subtree_with_its_products(db):
    kakao = _catalog(db)
    explorer = matching.Explorer(db)
    top = explorer.browse('')['tree']
    assert 'food.dairy: Molkereiprodukte & Eier - 2 products' in top and '#' not in top
    dairy = explorer.browse('food.dairy')['tree']
    assert f'food.dairy.milk_drinks: Milchgetränke & Kakao (Kakao, Drink, Actimel): #{kakao.id} Kakao' in dairy
    assert 'food.dairy.eggs: Eier: (empty)' in dairy
    assert 'error' in explorer.browse('food.nope')


def test_big_subtrees_show_one_level_only(db, monkeypatch):
    _catalog(db)
    monkeypatch.setattr(matching, 'BROWSE_LIMIT', 1)
    dairy = matching.Explorer(db).browse('food.dairy')
    assert 'food.dairy.milk: Milch (H-Milch, Frischmilch, Hafermilch) - 1 products' in dairy['tree'] and '#' not in dairy['tree']


def test_search_finds_products_by_name_and_learned_receipt_text(db):
    kakao = _catalog(db)
    explorer = matching.Explorer(db)
    assert explorer.search('weihenst kakao')['products'][0].startswith(f'#{kakao.id} Kakao - ')
    assert explorer.search('H-Milch')['products'][0].split(' - ')[0].endswith('H-Milch 1,5%')
    assert {c['id'] for c in explorer.search('Kakao')['categories']} == {'food.dairy.milk_drinks'}
    assert 'error' in explorer.search('x')
    assert db.query(Product).count() == 2
