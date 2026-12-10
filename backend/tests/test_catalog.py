"""Categories created in the app: sync keeps them, names are checked, products stay in leaves."""
import pytest

from app import matching, taxonomy
from app.config import get_settings
from app.models import Category


def test_user_category_survives_sync_and_gets_a_readable_id(db, client):
    r = client.post('/api/categories', json={'parent_id': 'food.dairy', 'name': 'Kürbis-Püree'})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c['id'] == 'food.dairy.kuerbis_pueree' and c['source'] == 'user' and c['is_leaf'] and c['confirmed']
    taxonomy.sync(db, get_settings().taxonomy_file)
    db.expire_all()
    assert db.get(Category, c['id']).active


def test_same_name_is_reused_and_catch_alls_are_refused(db, client):
    a = client.post('/api/categories', json={'parent_id': 'food.dairy', 'name': 'Pürees'}).json()
    b = client.post('/api/categories', json={'parent_id': 'food.dairy', 'name': ' pürees '}).json()
    assert a['id'] == b['id']
    for bad in ('Sonstiges', '', 'x' * 81):
        assert client.post('/api/categories', json={'parent_id': 'food.dairy', 'name': bad}).status_code == 400
    assert client.post('/api/categories', json={'parent_id': 'nope', 'name': 'Pürees'}).status_code == 400


def test_id_collision_with_an_inactive_node_gets_a_suffix(db):
    db.add(Category(id='food.dairy.pueree', name='Alt', parent_id='food.dairy', synonyms=[], active=False, source='user'))
    db.flush()
    assert taxonomy.create_category(db, 'food.dairy', 'Püree').id == 'food.dairy.pueree_2'


def test_products_stay_in_leaves(db, client):
    matching.get_or_create_product(db, 'Joghurt', 'food.dairy.yogurt', 'kg', 'user')
    db.commit()
    r = client.post('/api/categories', json={'parent_id': 'food.dairy.yogurt', 'name': 'Skyr'})
    assert r.status_code == 400 and 'leaf' in r.text
    db.expire_all()
    assert db.get(Category, 'food.dairy.yogurt.skyr') is None                # rolled back


def test_delete_only_empty_app_categories(db, client):
    c = client.post('/api/categories', json={'parent_id': 'food.dairy', 'name': 'Pürees'}).json()
    p = client.post('/api/products', json={'name': 'Kürbispüree', 'category_id': c['id']}).json()
    assert client.delete(f"/api/categories/{c['id']}").status_code == 400
    assert client.delete(f"/api/products/{p['id']}").status_code == 200
    assert client.delete(f"/api/categories/{c['id']}").status_code == 200
    assert client.delete('/api/categories/food.dairy.milk').status_code == 400   # base catalog


def test_rename_and_confirm(db, client):
    c = taxonomy.create_category(db, 'food.dairy', 'Pürees', source='llm')
    db.commit()
    assert not c.confirmed
    r = client.put(f'/api/categories/{c.id}', json={'confirmed': True}).json()
    assert r['confirmed']
    assert client.put(f'/api/categories/{c.id}', json={'name': 'Milch'}).status_code == 400   # sibling exists
    assert client.put(f'/api/categories/{c.id}', json={'name': 'Fruchtpürees'}).json()['name'] == 'Fruchtpürees'


def test_filing_a_product_confirms_an_llm_category(db, client):
    c = taxonomy.create_category(db, 'food.dairy', 'Pürees', source='llm')
    db.commit()
    client.post('/api/products', json={'name': 'Kürbispüree', 'category_id': c.id})
    db.expire_all()
    assert db.get(Category, c.id).confirmed


@pytest.mark.parametrize('name,expected', [('Säfte & Nektare', 'saefte_nektare'), ('Crème fraîche', 'creme_fraiche'),
                                           ('!!!', 'kategorie')])
def test_slug(name, expected):
    assert taxonomy.slug(name) == expected
