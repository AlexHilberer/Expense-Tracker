"""Quantities: how many packs, how much per pack, how much in total, price per kg / l / piece.

count        packs bought (printed quantity, 1 if none; 1 for weighed items)
pack_size    content of one pack in the base unit (kg | l | pcs), from the article text or the LLM
amount       total bought in the base unit: weight for weighed items, else count x pack_size (or count pcs)
unit_price_normalized   paid_total / amount
"""
import re
from decimal import ROUND_HALF_UP, Decimal

BASE = {'g': ('kg', Decimal('0.001')), 'gr': ('kg', Decimal('0.001')), 'kg': ('kg', Decimal(1)),
        'ml': ('l', Decimal('0.001')), 'cl': ('l', Decimal('0.01')), 'l': ('l', Decimal(1)), 'ltr': ('l', Decimal(1)),
        'st': ('pcs', Decimal(1)), 'stk': ('pcs', Decimal(1)), 'stck': ('pcs', Decimal(1)), 'pcs': ('pcs', Decimal(1)),
        'er': ('pcs', Decimal(1))}

_NUM = r'(\d+(?:[.,]\d+)?)'
_UNIT = r'(kg|gr|g|ml|cl|ltr|l|stck|stk|st|er)'
# '4x150g', '2×70ST', '6 x 0,33l'
_MULTI = re.compile(rf'(\d+)\s*[x×*]\s*{_NUM}\s*{_UNIT}(?![a-zäöü])', re.I)
# '250g', '1L', '1,5 l', '6ST', 'Bals.Bianco 500ml', 'suess250g'
_SINGLE = re.compile(rf'(?<!\d)(?<!\d[.,]){_NUM}\s*{_UNIT}(?![a-zäöü])', re.I)


def _dec(s: str) -> Decimal:
    return Decimal(s.replace(',', '.'))


def to_base(size, unit: str | None) -> tuple[Decimal, str] | None:
    """(500, 'g') -> (0.5, 'kg'). Unknown unit -> None."""
    if size is None or not unit or unit.lower() not in BASE:
        return None
    base, factor = BASE[unit.lower()]
    return Decimal(str(size)) * factor, base


def parse_pack(raw_text: str) -> tuple[Decimal, str] | None:
    """Pack content printed in the article text, in the base unit; None if nothing is printed."""
    text = raw_text or ''
    if m := _MULTI.search(text):
        return to_base(int(m.group(1)) * _dec(m.group(2)), m.group(3))
    hits = [to_base(_dec(m.group(1)), m.group(2)) for m in _SINGLE.finditer(text)]
    hits = [h for h in hits if h and h[0] > 0]
    return hits[-1] if hits else None   # the size usually comes last ('Paprika Mix 500g')


def is_weighed(quantity, unit: str | None) -> bool:
    return bool(unit) and unit.lower() in ('kg', 'g') and quantity is not None


def compute(quantity, unit: str | None, paid_total, pack: tuple[Decimal, str] | None) -> dict:
    """Returns count, amount, amount_unit, unit_price_normalized for one receipt line."""
    q = Decimal(str(quantity)) if quantity is not None else None
    if is_weighed(q, unit):
        amount, amount_unit = to_base(q, unit)
        count = Decimal(1)
    else:
        count = q if q and q > 0 else Decimal(1)
        if pack:
            amount, amount_unit = count * pack[0], pack[1]
        else:
            amount, amount_unit = count, 'pcs'
    price = None
    if paid_total is not None and amount:
        price = (Decimal(str(paid_total)) / amount).quantize(Decimal('0.001'), ROUND_HALF_UP)
    return {'count': count, 'amount': amount.quantize(Decimal('0.001')), 'amount_unit': amount_unit,
            'unit_price_normalized': price}
