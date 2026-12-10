"""Catalog assistant: tool loop with a scripted fake model; proposals never write, apply is all or nothing."""
import json

import pytest

from app import assistant, matching
from app.models import Category, Product
from tests.fakes import jpeg, upload_receipt


def call(tool, **args):
    return {'type': 'function_call', 'call_id': f'c-{tool}-{len(json.dumps(args))}', 'name': tool,
            'arguments': json.dumps(args)}


def say(text):
    return {'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}


class Script:
    """Returns the given rounds in order and records every request."""

    def __init__(self, *rounds):
        self.rounds, self.seen = list(rounds), []

    def __call__(self, settings, *, instructions, input, tools, model=None):
        self.seen.append({'instructions': instructions, 'input': list(input)})
        out = self.rounds.pop(0) if self.rounds else [call('search', query='milch')]
        return {'output': out, 'usage': {'input_tokens': 10, 'output_tokens': 2}}


def _ask(client, text, context=None):
    r = client.post('/api/assistant', json={'messages': [{'role': 'user', 'content': text}], 'context': context or {}})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def item(client, fakes):
    r = upload_receipt(client, jpeg(41))
    return {**next(i for i in r['items'] if i['type'] == 'product'), 'receipt_id': r['id']}


def test_two_step_exploration_round_trip_with_steps_for_the_chat(client, monkeypatch):
    s = Script([call('search', query='Joghurt'), call('outline', category_id='food.dairy')],
               [call('products', category_id='food.dairy.yogurt')], [say('Das gehört zu Joghurt & Quark.')])
    monkeypatch.setattr(assistant.llm, 'respond', s)
    res = _ask(client, 'Wohin mit Skyr?', {'category_id': 'food.dairy'})
    assert res['reply'] == 'Das gehört zu Joghurt & Quark.' and res['proposals'] == []
    prompt = s.seen[0]['instructions']
    assert 'food.dairy: Molkereiprodukte & Eier' in prompt and 'food.dairy.yogurt' not in prompt   # top level only
    assert 'Kontext: der Nutzer schaut' in prompt
    outs = [i['output'] for i in s.seen[1]['input'] if i.get('type') == 'function_call_output']
    assert 'food.dairy.yogurt' in outs[0] and 'food.dairy.yogurt: Joghurt & Quark' in outs[1]
    assert res['usage']['steps'] == ['Suche „Joghurt“', 'Gliederung: Molkereiprodukte & Eier',
                                     'Produkte: Molkereiprodukte & Eier › Joghurt & Quark']


def test_proposals_do_not_write_and_apply_creates_and_assigns(client, monkeypatch, db, item):
    s = Script([call('propose_create_category', parent_id='food.dairy', name='Pürees', synonyms=['Mus'])],
               [call('propose_assign_item', item_id=item['id'], product_name='Kürbispüree',
                     category_id='food.dairy.puerees')],
               [say('Vorschlag steht.')])
    monkeypatch.setattr(assistant.llm, 'respond', s)
    res = _ask(client, 'Das ist Kürbispüree', {'item_id': item['id']})
    assert [p['type'] for p in res['proposals']] == ['create_category', 'assign_item']
    assert 'Neue Kategorie „Pürees“' in res['proposals'][0]['label']
    assert db.get(Category, 'food.dairy.puerees') is None                         # nothing written yet
    r = client.post('/api/assistant/apply', json={'actions': res['proposals']})
    assert r.status_code == 200, r.text
    db.expire_all()
    c = db.get(Category, 'food.dairy.puerees')
    assert c.source == 'assistant' and c.confirmed and c.synonyms == ['Mus']
    p = db.scalar(matching.select(Product).where(Product.name == 'Kürbispüree'))
    assert p.category_id == c.id and p.confirmed


def test_apply_is_all_or_nothing(client, db):
    matching.get_or_create_product(db, 'Joghurt', 'food.dairy.yogurt', 'kg', 'user')
    db.commit()
    actions = [{'type': 'create_category', 'id': 'x', 'parent_id': 'food.dairy', 'name': 'Pürees', 'synonyms': []},
               {'type': 'create_category', 'id': 'y', 'parent_id': 'food.dairy.yogurt', 'name': 'Skyr', 'synonyms': []}]
    r = client.post('/api/assistant/apply', json={'actions': actions})
    assert r.status_code == 400 and 'leaf' in r.text
    db.expire_all()
    assert db.get(Category, 'food.dairy.puerees') is None
    joghurt = db.scalar(matching.select(Product).where(Product.name == 'Joghurt'))
    actions.append({'type': 'edit_product', 'product_id': joghurt.id, 'name': None, 'category_id': 'y'})
    assert client.post('/api/assistant/apply', json={'actions': actions}).status_code == 200
    db.expire_all()
    assert db.get(Product, joghurt.id).category_id == 'food.dairy.yogurt.skyr'


def test_only_the_context_line_can_be_assigned_and_errors_go_back_to_the_model(client, monkeypatch, item):
    s = Script([call('propose_assign_item', item_id=item['id'] + 999, product_name='X', category_id='food.dairy.milk'),
                call('propose_edit_product', product_id=123456, name='X', category_id=None),
                call('propose_create_category', parent_id='food.dairy', name='Sonstiges', synonyms=[])],
               [say('Geht nicht.')])
    monkeypatch.setattr(assistant.llm, 'respond', s)
    res = _ask(client, 'Ordne zu', {'item_id': item['id']})
    assert res['proposals'] == []
    errors = [json.loads(i['output'])['error'] for i in s.seen[1]['input'] if i.get('type') == 'function_call_output']
    assert len(errors) == 3 and 'Kontext' in errors[0] and 'catch-all' in errors[2]


def test_assignment_needs_a_leaf(client, monkeypatch, item):
    s = Script([call('propose_assign_item', item_id=item['id'], product_name='Kakao', category_id='food.dairy')],
               [say('ok')])
    monkeypatch.setattr(assistant.llm, 'respond', s)
    assert _ask(client, 'x', {'item_id': item['id']})['proposals'] == []
    assert 'kein Blatt' in s.seen[1]['input'][-1]['output']


def test_round_limit(client, monkeypatch):
    s = Script()
    monkeypatch.setattr(assistant.llm, 'respond', s)
    res = _ask(client, 'Endlosschleife')
    assert len(s.seen) == assistant.MAX_ROUNDS and res['usage']['rounds'] == assistant.MAX_ROUNDS
    assert res['reply']


def test_conversation_must_end_with_the_user(client):
    r = client.post('/api/assistant', json={'messages': [{'role': 'assistant', 'content': 'Hallo'}]})
    assert r.status_code == 400
    r = client.post('/api/assistant', json={'messages': [{'role': 'system', 'content': 'x'}, {'role': 'user', 'content': 'y'}]})
    assert r.status_code == 400


def test_renaming_from_a_line_renames_the_product_for_all_purchases(client, monkeypatch, db, item):
    pid = item['product']['id']
    s = Script([call('propose_edit_product', product_id=pid, name='Kakaogetränk', category_id=None)], [say('Umbenannt.')])
    monkeypatch.setattr(assistant.llm, 'respond', s)
    res = _ask(client, 'Das Produkt soll Kakaogetränk heißen', {'item_id': item['id']})
    assert f'product_id={pid}' in s.seen[0]['instructions'] and '1 Käufe' in s.seen[0]['instructions']
    assert res['proposals'][0]['label'] == 'Produkt „Kakao“ umbenennen in „Kakaogetränk“ (alle 1 Käufe) · künftige Bons damit kommen zur Prüfung'
    assert client.post('/api/assistant/apply', json={'actions': res['proposals']}).status_code == 200
    db.expire_all()
    assert db.get(Product, pid).name == 'Kakaogetränk'
    line = next(i for i in client.get(f"/api/receipts/{item['receipt_id']}").json()['items'] if i['id'] == item['id'])
    assert line['product']['name'] == 'Kakaogetränk'
