from decimal import Decimal as D

import pytest

from app.quantities import compute, parse_pack


@pytest.mark.parametrize('text, expected', [
    ('Bio BB Butter suess250g', (D('0.25'), 'kg')),
    ('Weihenstephan Kakao 1L', (D(1), 'l')),
    ('Hengstenberg Bals.Bianco 500ml', (D('0.5'), 'l')),
    ('Bio BB NL Eier 6ST', (D(6), 'pcs')),
    ('AL Jogh.3.5% 4x150g VLOG', (D('0.6'), 'kg')),
    ('Fav.Feuch.TopaSens.2×70ST', (D(140), 'pcs')),
    ('JA! H-MILCH 1,5% 1L', (D(1), 'l')),
    ('MultiPower 3er', (D(3), 'pcs')),
    ('Gemüsezwiebeln750g', (D('0.75'), 'kg')),
    ('Bio BB Studentenfut.200g', (D('0.2'), 'kg')),
    ('Milch 3.5% Fett', None),
    ('Radieschen', None),
    ('Odol med 3 Zahncr.Orig', None),
    ('Leibniz Kekse sort.ab125', None),
])
def test_parse_pack(text, expected):
    got = parse_pack(text)
    assert (got and (got[0].normalize(), got[1])) == (expected and (expected[0].normalize(), expected[1]))


def test_weighed_item_uses_weight_as_amount():
    q = compute(D('0.503'), 'kg', D('6.99'), None)
    assert q['count'] == 1 and q['amount'] == D('0.503') and q['amount_unit'] == 'kg'
    assert q['unit_price_normalized'] == D('13.897')


def test_packs_multiply_with_pack_size():
    q = compute(2, None, D('2.50'), (D('0.25'), 'kg'))     # 2 x butter 250 g, paid 2.50
    assert q['amount'] == D('0.500') and q['unit_price_normalized'] == D('5.000')


def test_without_pack_size_counts_pieces():
    q = compute(None, None, D('0.69'), None)
    assert (q['count'], q['amount'], q['amount_unit']) == (1, D('1.000'), 'pcs')
