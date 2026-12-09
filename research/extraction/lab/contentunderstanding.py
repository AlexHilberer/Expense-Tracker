"""Reference only: how the Azure Content Understanding comparison was run (SYSTEM_SKETCH.md 12c).

Not part of the recommended pipeline (no quality gain over the hybrid, extra cost, less control). Kept so the
comparison can be repeated. Requirements on the Foundry resource:
- PATCH /contentunderstanding/defaults must map the completion deployment (e.g. gpt-6-luna) AND an embedding
  deployment (custom analyzers refuse to be created without one, even if they never use it).
- The analyzer created here is temporary; delete it afterwards.

Usage (python -m lab.contentunderstanding):
  create <analyzer_id> | analyze <analyzer_id> <file>... | delete <analyzer_id>
"""
import base64
import json
import sys
import time
from pathlib import Path

from . import config
from .http import request

API = 'api-version=2025-11-01'

_num = lambda d: {'type': 'number', 'method': 'extract', 'description': d}
_str = lambda d: {'type': 'string', 'method': 'extract', 'description': d}
FIELD_SCHEMA = {
    'name': 'GermanReceipt',
    'fields': {
        'StoreChain': _str('Retail chain name'),
        'TransactionDate': {'type': 'date', 'method': 'extract', 'description': 'Date of purchase'},
        'Total': _num('Amount to pay (zu zahlen / SUMME / TOTAL)'),
        'TseTransactionNumber': _str('TSE Transaktionsnummer / TA-Nummer'),
        'Lines': {'type': 'array', 'method': 'generate',
                  'description': 'Article, deposit and deposit-return lines in printed order. Discount rows are not '
                                 'separate entries; attach them to the article directly above.',
                  'items': {'type': 'object', 'properties': {
                      'RawText': _str('Article name exactly as printed, without quantity/price'),
                      'LineTotal': _num('Amount printed for the line before discounts'),
                      'VatCode': _str('VAT code at the line end'),
                      'DiscountText': _str('Discount row directly below this article, empty if none'),
                      'DiscountAmount': _num('Amount of that discount row, negative'),
                      'DiscountKind': {'type': 'string', 'method': 'classify',
                                       'enum': ['none', 'markdown_sticker', 'promo', 'app_coupon', 'free_item', 'other'],
                                       'description': "'RABATT xx%' = markdown_sticker; 'Lidl Plus Rabatt' = app_coupon; "
                                                      "Preisvorteil/Rabattaktion = promo; GRATIS = free_item"}}}},
    }}


def _headers(s):
    return {'Ocp-Apim-Subscription-Key': s.llm_key, 'Content-Type': 'application/json'}


def _poll(s, url):
    while True:
        time.sleep(3)
        _, _, d = request('GET', url, headers=_headers(s))
        if d.get('status', '').lower() in ('succeeded', 'failed', 'canceled'):
            return d


def create(s, analyzer_id):
    base = f'{s.foundry_base}/contentunderstanding'
    body = {'description': 'TEMP receipt test analyzer (safe to delete)', 'baseAnalyzerId': 'prebuilt-document',
            'config': {'returnDetails': True, 'enableOcr': True, 'enableLayout': True,
                       'estimateFieldSourceAndConfidence': True},
            'fieldSchema': FIELD_SCHEMA, 'models': {'completion': s.llm_model}}
    _, h, _ = request('PUT', f'{base}/analyzers/{analyzer_id}?{API}', headers=_headers(s), body=body)
    return _poll(s, h['Operation-Location'])['status']


def analyze(s, analyzer_id, path):
    base = f'{s.foundry_base}/contentunderstanding'
    mime = {'.pdf': 'application/pdf', '.txt': 'text/plain'}.get(Path(path).suffix.lower(), 'image/jpeg')
    body = {'inputs': [{'data': base64.b64encode(Path(path).read_bytes()).decode(), 'mimeType': mime}]}
    _, h, _ = request('POST', f'{base}/analyzers/{analyzer_id}:analyze?{API}', headers=_headers(s), body=body)
    return _poll(s, h['Operation-Location'])


def delete(s, analyzer_id):
    return request('DELETE', f'{s.foundry_base}/contentunderstanding/analyzers/{analyzer_id}?{API}',
                   headers=_headers(s))[0]


if __name__ == '__main__':
    settings = config.load()
    cmd, aid, *files = sys.argv[1:]
    if cmd == 'create':
        print(create(settings, aid))
    elif cmd == 'delete':
        print(delete(settings, aid))
    elif cmd == 'analyze':
        for f in files:
            res = analyze(settings, aid, f)
            print(Path(f).name, res.get('status'), json.dumps(res.get('usage') or res.get('result', {}).get('usage'))[:300])
