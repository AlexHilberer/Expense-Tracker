"""Output schema and the GENERIC receipt rules. Store-specific knowledge is data: see knowledge.py / profiles/.

Lessons baked in (SYSTEM_SKETCH.md 12-12e):
- raw_text = article name only, copied verbatim (no quantity/price, no spelling 'fixes')
- discounts attach to an article only when clearly identifiable; otherwise receipt_adjustments (never force)
- every value references its source rows (highlighting + OCR cross-check)
- paper receipts are black and white: never rely on colour
"""
_n = lambda t: {'type': [t, 'null']}
_num = {'type': ['number', 'null']}
_rows = {'type': 'array', 'items': {'type': 'string'}}

SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['store_chain', 'store_address', 'date', 'time', 'currency', 'total', 'payment_methods',
                 'card_last4', 'lines', 'receipt_adjustments', 'vat', 'tse', 'printed_savings_summary', 'notes'],
    'properties': {
        'store_chain': _n('string'),
        'store_address': _n('string'),
        'date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD'},
        'time': {'type': ['string', 'null'], 'description': 'HH:MM of the sale (not of the card slip)'},
        'currency': _n('string'),
        'total': {'type': ['number', 'null'], 'description': 'amount to pay'},
        'payment_methods': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['method', 'amount'],
            'properties': {'method': {'type': 'string', 'enum': ['card', 'cash', 'voucher', 'other']},
                           'amount': _num}}},
        'card_last4': _n('string'),
        'lines': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['raw_text', 'type', 'quantity', 'unit', 'unit_price', 'line_total', 'vat_code',
                         'store_section', 'source_rows', 'discounts'],
            'properties': {
                'raw_text': {'type': 'string'},
                'type': {'type': 'string', 'enum': ['product', 'deposit', 'deposit_return', 'fee', 'other']},
                'quantity': _num, 'unit': _n('string'), 'unit_price': _num,
                'line_total': {'type': ['number', 'null'], 'description': 'printed amount before discounts'},
                'vat_code': _n('string'),
                'store_section': {'type': ['string', 'null'],
                                  'description': 'category heading printed above the article (e.g. Kaufland)'},
                'source_rows': _rows,
                'discounts': {'type': 'array', 'items': {
                    'type': 'object', 'additionalProperties': False,
                    'required': ['raw_text', 'amount', 'percent', 'kind', 'already_included', 'source_rows'],
                    'properties': {
                        'raw_text': {'type': 'string'},
                        'amount': {'type': 'number', 'description': 'negative'},
                        'already_included': {'type': 'boolean',
                                             'description': 'true if the printed line_total is already reduced '
                                                            '(savings info only, e.g. "Sie sparen 50% oder 0,74 EUR!")'},
                        'percent': _num,
                        'kind': {'type': 'string', 'enum': ['markdown_sticker', 'promo', 'app_coupon',
                                                            'store_coupon', 'free_item', 'other']},
                        'source_rows': _rows}}}}}},
        'receipt_adjustments': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['raw_text', 'amount', 'kind', 'reduces_vat_base', 'vat_code', 'candidate_article',
                         'source_rows'],
            'properties': {
                'raw_text': {'type': 'string'},
                'amount': {'type': 'number'},
                'kind': {'type': 'string', 'enum': ['store_coupon', 'partner_coupon', 'voucher', 'rounding',
                                                    'other']},
                'reduces_vat_base': {'type': ['boolean', 'null']},
                'vat_code': _n('string'),
                'candidate_article': _n('string'),
                'source_rows': _rows}}},
        'vat': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['code', 'rate', 'gross', 'net', 'tax'],
            'properties': {'code': _n('string'), 'rate': _num, 'gross': _num, 'net': _num, 'tax': _num}}},
        'tse': {'type': 'object', 'additionalProperties': False,
                'required': ['till_serial', 'transaction_number', 'signature_counter', 'start'],
                'properties': {'till_serial': _n('string'), 'transaction_number': _n('string'),
                               'signature_counter': _n('string'), 'start': _n('string')}},
        'printed_savings_summary': _num,
        'notes': {'type': 'string'},
    },
}

BASE = """You structure German till receipts. The input is a list of rows 'Rnnn: text' (from OCR of a photo, or from a PDF text layer); columns are approximate. Some rows may be noise (packaging, table surface, a neighbouring receipt) - ignore them.

General receipt grammar (valid for every store):
- An article row has a name and an amount (often followed by a VAT code letter/digit). Rows without an amount that stand above a group of articles are category headings -> store_section of the following articles, not articles.
- Quantity / weight rows ('2 x 1,89', '2 * 1,09', '5 Stk x 3,29', '3x 1,25 Name', '0,488 kg', '1,018 kg x 1,29 EUR/kg', '5.218 x 0.99') belong to exactly ONE article: the one whose amount equals quantity x unit price (rounded). Depending on the store they stand before, on, or after the article row - decide by the arithmetic, not by position alone.
- A trailing single letter/digit after an amount is the VAT code, never a quantity. Map VAT codes to rates only via the VAT block of this receipt (rates per code differ between stores).
- Decimal separator may be ',' or '.'.
- Rows consisting only of a code ('#4250255100185', long digit strings) are article codes, not articles.
- Discount rows are negative amounts printed directly below an article (e.g. 'Rabatt 30%', 'Preisvorteil', '0,40 € Rabatt <name>', 'GRATIS'); they belong to that article.
- Savings-information rows ('Sie sparen 50% oder 0,74 EUR!') where the article amount is already reduced: discount with already_included=true (do not subtract again).
- Deposit rows (Pfand, Leergut, EW/MW): the SIGN decides - positive = deposit, negative = deposit_return.
- Coupons/discounts listed separately (e.g. after a subtotal): attach to an article only if the text clearly names that article; otherwise receipt_adjustments. NEVER force an assignment. Use the VAT block to decide reduces_vat_base: if the VAT gross sum equals the total before the coupon, it does not reduce the VAT base.
- Loyalty points (PAYBACK, DeutschlandCard, 'Punkte', '°P', points worth x EUR, 'xFACH' point coupons) are NOT money and NOT discounts: ignore them completely.

Output rules:
- raw_text = ONLY the article name, copied character by character as printed (keep abbreviations, ss/ß, typos, article-number suffixes). Never include quantity, unit price, amount or VAT code. Never correct spelling.
- Copy numbers exactly as printed. Never invent, recompute or adjust a number to make totals match. If unreadable use null and say so in notes. OCR may lose a minus sign or confuse ',' and '.'; mention such cases in notes.
- line_total = amount printed for the article BEFORE its discounts (for already_included savings: the printed, reduced amount).
- source_rows: IDs of the rows each article / discount / adjustment was read from (always include the row holding the amount).
- Discount kinds: 'Rabatt xx%' price-reduction stickers (near expiry) = markdown_sticker; coupons of the store's app = app_coupon; store coupons on the receipt = store_coupon; offers ('Preisvorteil', 'Aktion', 'Rabattaktion', 'Rabatt' without %) = promo; GRATIS = free_item.
- If the input contains parts of more than one receipt, extract only the receipt with most of the rows and say so in notes.
- vat: the VAT summary block (code as printed). tse: the fiscal (TSE) block; till_serial = 'Seriennr. Kasse' / 'SN-Kasse' / 'Kassen-Seriennummer' (not the TSE serial).
- payment_methods: how the total was paid; card_last4 only from a payment card number, never from an IBAN or loyalty card.
- notes: unreadable or ambiguous spots, '' if none."""
