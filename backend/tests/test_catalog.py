"""Categories created in the app: sync keeps them, names are checked, products stay in leaves."""
import pytest

from app import matching, taxonomy, worker
from app.config import get_settings
from app.models import Category
from tests.fakes import explorer, jpeg, upload_files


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


def test_a_top_level_category_never_takes_products(db, client):
    db.add(Category(id='pets', name='Haustiere', parent_id=None, source='user'))   # top level without children
    db.commit()
    assert 'pets' not in taxonomy.leaves(db)
    r = client.post('/api/products', json={'name': 'Katzenfutter', 'category_id': 'pets'})
    assert r.status_code == 400 and 'leaf' in r.text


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


# ---------------------------------------------------------------- upload LLM proposes categories

def _llm_proposing(proposal, seen=None):
    def fake(settings, *, instructions, content, schema, name='result', model=None):
        text = content[0]['text']
        if seen is not None:
            seen.append((text, schema))
        lines = text.split('Lines:\n')[1].splitlines()
        return {'items': [{'index': i, 'product_id': None, 'product': f'Püree {i}', 'category': 'food.dairy.desserts',
                           'new_category': proposal, 'base_unit': 'kg', 'confidence': 0.7, 'pack_size': None,
                           'pack_unit': None} for i, _ in enumerate(lines)]}, {}
    return fake


def _second_product_line(fakes):
    line = dict(fakes.receipt['lines'][0], raw_text='Kürbispüree 190g', discounts=[])
    fakes.receipt['lines'].append(line)


def test_upload_llm_creates_an_unconfirmed_category_shared_by_its_lines(client, fakes, monkeypatch, db):
    _second_product_line(fakes)
    seen = []
    monkeypatch.setattr(matching.llm, 'respond', explorer(_llm_proposing({'parent_id': 'food.dairy', 'name': 'Pürees'}, seen)))
    up = upload_files(client, jpeg(31))
    worker.drain()
    text, schema = seen[0]
    group_enum = schema['properties']['items']['items']['properties']['new_category']['anyOf'][1]['properties']['parent_id']['enum']
    assert 'food.dairy' in group_enum and 'food.dairy.milk' not in group_enum
    cats = [c for c in client.get('/api/categories').json() if c['source'] == 'llm']
    assert [(c['id'], c['confirmed'], c['is_leaf']) for c in cats] == [('food.dairy.puerees', False, True)]
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    r = client.get(f'/api/receipts/{rid}').json()
    assert r['status'] == 'needs_review'
    products = [i['product'] for i in r['items'] if i['type'] == 'product']
    assert {p['category_id'] for p in products} == {cats[0]['id']}
    trace = client.get(f'/api/receipts/{rid}/debug').json()['runs'][0]['trace']['matching']
    assert trace['new_categories'] == [{'id': cats[0]['id'], 'name': 'Pürees', 'parent_id': 'food.dairy'}]


def test_refused_category_falls_back_to_the_leaf(client, fakes, monkeypatch):
    monkeypatch.setattr(matching.llm, 'respond', explorer(_llm_proposing({'parent_id': 'food.dairy', 'name': 'Sonstiges'})))
    up = upload_files(client, jpeg(32))
    worker.drain()
    assert not [c for c in client.get('/api/categories').json() if c['source'] == 'llm']
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    item = next(i for i in client.get(f'/api/receipts/{rid}').json()['items'] if i['type'] == 'product')
    assert item['product']['category_id'] == 'food.dairy.desserts'
    trace = client.get(f'/api/receipts/{rid}/debug').json()['runs'][0]['trace']['matching']
    assert trace['new_categories'][0]['refused']['name'] == 'Sonstiges'
