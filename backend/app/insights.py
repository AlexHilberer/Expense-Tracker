"""Less obvious findings under /api/stats/insights: what is bought regularly, price moves, cheapest store, rhythm."""
from collections import Counter, defaultdict
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .auth import require_user
from .db import get_db
from .models import Receipt, ReceiptItem
from .stats import _counted, _store_labels, _store_name

router = APIRouter(prefix='/api/stats', dependencies=[Depends(require_user)])
MIN_REGULAR_PURCHASES = 3
MIN_PRICE_MOVE_PERCENT = 5


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _by_product(items: list[ReceiptItem]) -> dict[int, list[ReceiptItem]]:
    groups = defaultdict(list)
    for item in items:
        if item.product is not None and item.receipt.purchase_date:
            groups[item.product_id].append(item)
    return groups


def _comparable(items: list[ReceiptItem]) -> list[ReceiptItem]:
    """Items with a unit price in the product's most common unit (kg, l or pcs are never mixed)."""
    priced = [i for i in items if i.unit_price_normalized is not None and i.amount_unit]
    if not priced:
        return []
    unit = Counter(i.amount_unit for i in priced).most_common(1)[0][0]
    return [i for i in priced if i.amount_unit == unit]


def basket(receipts: list[Receipt], labels: dict[str, str]) -> dict:
    totals = [r for r in receipts if r.total is not None]
    dated = sorted(r.purchase_date for r in totals if r.purchase_date)
    weeks = max((dated[-1] - dated[0]).days + 1, 7) / 7 if dated else 1
    biggest = max(totals, key=lambda r: r.total, default=None)
    return {'receipts': len(totals), 'avg_total': round(float(_mean([r.total for r in totals])), 2) if totals else None,
            'avg_items': round(_mean([sum(1 for i in r.items if i.type == 'product') for r in totals]), 1) if totals else None,
            'per_week': round(len(totals) / weeks, 1),
            'biggest': biggest and {'id': biggest.id, 'date': biggest.purchase_date and biggest.purchase_date.isoformat(),
                                    'store': labels.get(_store_name(biggest.store), _store_name(biggest.store)), 'total': float(biggest.total)}}


def weekdays(receipts: list[Receipt]) -> list[dict]:
    rows = [{'weekday': d, 'total': 0.0, 'receipts': 0} for d in range(7)]
    for r in receipts:
        if r.total is not None and r.purchase_date:
            rows[r.purchase_date.weekday()]['total'] += float(r.total)
            rows[r.purchase_date.weekday()]['receipts'] += 1
    return [{**row, 'total': round(row['total'], 2)} for row in rows]


def regular(groups: dict[int, list[ReceiptItem]]) -> list[dict]:
    out = []
    for items in groups.values():
        days = sorted({i.receipt.purchase_date for i in items})
        if len(days) < MIN_REGULAR_PURCHASES:
            continue
        out.append({'product_id': items[0].product_id, 'name': items[0].product.name, 'purchases': len(days),
                    'every_days': round((days[-1] - days[0]).days / (len(days) - 1), 1), 'last_bought': days[-1].isoformat(),
                    'spent': round(sum(float(i.paid_total or 0) for i in items), 2)})
    return sorted(out, key=lambda r: (-r['purchases'], -r['spent']))[:10]


def price_changes(groups: dict[int, list[ReceiptItem]]) -> dict:
    moves = []
    for items in groups.values():
        priced = sorted(_comparable(items), key=lambda i: i.receipt.purchase_date)
        if len(priced) < 4:
            continue
        half = len(priced) // 2
        before = _mean([float(i.unit_price_normalized) for i in priced[:half]])
        after = _mean([float(i.unit_price_normalized) for i in priced[half:]])
        percent = (after - before) / before * 100 if before else 0
        if abs(percent) >= MIN_PRICE_MOVE_PERCENT:
            moves.append({'product_id': priced[0].product_id, 'name': priced[0].product.name, 'unit': priced[0].amount_unit,
                          'before': round(before, 2), 'after': round(after, 2), 'percent': round(percent, 1)})
    moves.sort(key=lambda m: m['percent'])
    return {'up': [m for m in reversed(moves) if m['percent'] > 0][:5], 'down': [m for m in moves if m['percent'] < 0][:5]}


def store_compare(groups: dict[int, list[ReceiptItem]], labels: dict[str, str]) -> list[dict]:
    out = []
    for items in groups.values():
        priced = _comparable(items)
        per_store = defaultdict(list)
        for i in priced:
            per_store[labels.get(_store_name(i.receipt.store), _store_name(i.receipt.store))].append(i)
        if len(per_store) < 2:
            continue
        avg = {s: _mean([float(i.unit_price_normalized) for i in its]) for s, its in per_store.items()}
        cheapest = min(avg, key=avg.get)
        saving = sum(max(float(i.unit_price_normalized) - avg[cheapest], 0) * float(i.amount or 0)
                     for s, its in per_store.items() if s != cheapest for i in its)
        if saving >= 0.1:
            out.append({'product_id': priced[0].product_id, 'name': priced[0].product.name, 'unit': priced[0].amount_unit,
                        'cheapest': cheapest, 'saving': round(saving, 2),
                        'stores': [{'store': s, 'avg': round(a, 2), 'purchases': len(per_store[s])} for s, a in sorted(avg.items(), key=lambda kv: kv[1])]})
    return sorted(out, key=lambda r: -r['saving'])[:8]


def new_products(db: Session, items: list[ReceiptItem], date_from: date | None, date_to: date | None) -> dict:
    if date_from is None:
        return {'count': 0, 'top': []}
    first = dict(db.execute(_counted(select(ReceiptItem.product_id, func.min(Receipt.purchase_date)).join(Receipt)
                                     .where(ReceiptItem.product_id.is_not(None)).group_by(ReceiptItem.product_id), None, None)).all())
    spent = defaultdict(float)
    for item in items:
        if item.product is not None:
            spent[item.product_id] += float(item.paid_total or 0)
    fresh = [pid for pid, d in first.items() if d and date_from <= d <= (date_to or date.max) and pid in spent]
    names = {i.product_id: i.product.name for i in items if i.product is not None}
    top = sorted(fresh, key=lambda pid: -spent[pid])[:8]
    return {'count': len(fresh), 'top': [{'product_id': pid, 'name': names[pid], 'first_bought': first[pid].isoformat(), 'spent': round(spent[pid], 2)} for pid in top]}


@router.get('/insights')
def insights(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    items = db.scalars(_counted(select(ReceiptItem).join(Receipt).where(ReceiptItem.type == 'product').options(
        selectinload(ReceiptItem.product), selectinload(ReceiptItem.receipt).selectinload(Receipt.store)), date_from, date_to)).all()
    receipts = db.scalars(_counted(select(Receipt).options(selectinload(Receipt.store), selectinload(Receipt.items)), date_from, date_to)).all()
    labels, groups = _store_labels(db), _by_product(items)
    return {'basket': basket(receipts, labels), 'weekdays': weekdays(receipts), 'regular': regular(groups),
            'price_changes': price_changes(groups), 'store_compare': store_compare(groups, labels),
            'new_products': new_products(db, items, date_from, date_to)}
