"""Fake extraction pipeline and fake LLM shared by the API tests (DocInt and the LLM are never called)."""
import copy
import io
import json
import re

from PIL import Image

from app import worker
from app.extraction import pipeline, validate

ROWS = [{'id': 'R001', 'text': 'NETTO-ONLINE', 'doc': 0, 'page': 1, 'segment': 0,
         'polygons': [[10, 10, 200, 10, 200, 30, 10, 30]]},
        {'id': 'R002', 'text': 'Weihenstephan Kakao 1L   1,79 B', 'doc': 0, 'page': 1, 'segment': 0, 'polygons': []},
        {'id': 'R003', 'text': 'Rabatt 30%               -0,54', 'doc': 0, 'page': 1, 'segment': 0, 'polygons': []},
        {'id': 'R004', 'text': 'Leergut 0,25 EUR EW      0,25*A', 'doc': 0, 'page': 1, 'segment': 0, 'polygons': []},
        {'id': 'R005', 'text': 'SUMME [2]                1,50', 'doc': 0, 'page': 1, 'segment': 0, 'polygons': []},
        {'id': 'R006', 'text': 'TSE Transaktionsnummer: 100001', 'doc': 0, 'page': 1, 'segment': 0, 'polygons': []}]

RECEIPT = {
    'store_chain': 'Netto Marken-Discount', 'store_address': 'Musterstraße 1, 12345 Musterstadt',
    'date': '2026-12-01', 'time': '12:33', 'currency': 'EUR', 'total': 1.50,
    'payment_methods': [{'method': 'card', 'amount': 1.50}], 'card_last4': '0000',
    'vat': [{'code': 'A', 'rate': 19, 'gross': 0.25, 'net': 0.21, 'tax': 0.04},
            {'code': 'B', 'rate': 7, 'gross': 1.25, 'net': 1.17, 'tax': 0.08}],
    'tse': {'till_serial': 'NTO-000-00000-0', 'transaction_number': '100001', 'signature_counter': '200001',
            'start': None},
    'printed_savings_summary': None, 'notes': '',
    'lines': [{'raw_text': 'Weihenstephan Kakao 1L', 'type': 'product', 'quantity': None, 'unit': None,
               'unit_price': None, 'line_total': 1.79, 'vat_code': 'B', 'store_section': None,
               'source_rows': ['R002'],
               'discounts': [{'raw_text': 'Rabatt 30%', 'amount': -0.54, 'percent': 30, 'kind': 'markdown_sticker',
                              'already_included': False, 'source_rows': ['R003']}]},
              {'raw_text': 'Leergut 0,25 EUR EW', 'type': 'deposit', 'quantity': None, 'unit': None,
               'unit_price': None, 'line_total': 0.25, 'vat_code': 'A', 'store_section': None,
               'source_rows': ['R004'], 'discounts': []}],
    'receipt_adjustments': [],
}


class FakePipeline:
    def __init__(self):
        self.receipt = copy.deepcopy(RECEIPT)
        self.examples_seen = []
        self.chain = 'netto'

    def __call__(self, settings, paths, *, profiles, ocr_cache=None, examples_for=None, second_opinion=True,
                 on_stage=lambda stage: None):
        on_stage('reading')
        examples = examples_for('netto', '\n'.join(r['text'] for r in ROWS)) if examples_for else []
        self.examples_seen.append([e['receipt_id'] for e in examples])
        rec = copy.deepcopy(self.receipt)
        return [pipeline.SegmentResult(
            segment=0, method='hybrid', rows=ROWS, pages=[{'document_index': 0, 'page': 1, 'width': 400,
                                                           'height': 800, 'unit': 'pixel', 'angle': 0}],
            receipt=rec, usage={'input_tokens': 1}, trace={'chain': self.chain, 'detected_by': 'name',
                                                           'profile_version': 1, 'examples': []},
            instructions='fake', validation=validate.run(rec, ROWS), seconds=0.1)]


def fake_llm(settings, *, instructions, content, schema, name='result', model=None):
    if name == 'market':                                           # unknown chain: new market named as printed
        return {'market_id': None, 'new_name': content[0]['text'].split('\n')[0].removeprefix('Printed name: ')}, {}
    assert name == 'products'
    text = content[0]['text']
    lines = text.split('Lines:\n')[1].splitlines()
    known = re.search(r'#(\d+) Kakao\b', text)                 # behaves like the real model: reuse what it found
    return {'items': [{'index': i, 'product_id': int(known[1]) if known else None, 'product': 'Kakao', 'category': 'food.dairy.milk_drinks', 'base_unit': 'l',
                       'confidence': 0.95 if 'Kakao' in line else 0.4, 'pack_size': None, 'pack_unit': None}
                      for i, line in enumerate(lines)]}, {}


def explorer(answer=fake_llm, seen=None):
    """Matching model: searches for the first line once, then answers like `answer` on everything it has seen."""
    def respond(settings, *, instructions, input, tools, schema=None, name='result'):
        found = [i['output'] for i in input if i.get('type') == 'function_call_output']
        if tools and not found:
            first = input[0]['content'].split('Lines:\n')[1].splitlines()[0].split(': ', 1)[1]
            return {'output': [{'type': 'function_call', 'call_id': 'c1', 'name': 'search',
                                'arguments': json.dumps({'query': first})}], 'usage': {}}
        text = '\n'.join(found + [input[0]['content']])             # the lines stay last, as the fakes expect
        if seen is not None:
            seen.append((text, schema))
        res, _ = answer(settings, instructions=instructions, content=[{'type': 'input_text', 'text': text}],
                        schema=schema, name=name)
        return {'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(res)}]}],
                'usage': {}}
    return respond


def jpeg(color=128):
    buf = io.BytesIO()
    Image.new('L', (60, 120), color).save(buf, 'JPEG')
    return buf.getvalue()


def upload_files(client, *payloads):
    files = [('files', (f'p{i}.jpg', p, 'image/jpeg')) for i, p in enumerate(payloads)]
    r = client.post('/api/uploads', files=files)
    assert r.status_code == 200, r.text
    return r.json()


def upload_receipt(client, *payloads) -> dict:
    """Upload photos, run the worker and return the first resulting receipt."""
    up = upload_files(client, *payloads)
    worker.drain()
    rid = client.get(f"/api/uploads/{up['id']}").json()['receipts'][0]['id']
    return client.get(f'/api/receipts/{rid}').json()
