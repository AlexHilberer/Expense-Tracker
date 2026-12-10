"""Less obvious findings under /api/stats/insights (cheapest store, rhythm, new products) and price history of a selection."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .auth import require_user
from .db import get_db
from .models import Product, Receipt, ReceiptItem
from .stats import _counted, _store_labels, _store_name

router = APIRouter(prefix='/api/stats', dependencies=[Depends(require_user)])


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _by_product(items: list[ReceiptItem]) -> dict[int, list[ReceiptItem]]:
    groups = defaultdict(list)
    for item in items:
        if item.product is not None and item.receipt.purchase_date:
            groups[item.product_id].append(item)
    return groups


def normal_total(item: ReceiptItem) -> float:
    """The price before any discount: printed total plus discounts already taken off in it."""
    return float(item.line_total or 0) - sum(float(d.amount) for d in item.discounts if d.already_included)


def _normal_unit(item: ReceiptItem) -> float:
    return normal_total(item) / float(item.amount)


def _comparable(items: list[ReceiptItem]) -> list[ReceiptItem]:
    """Items with an amount in the most common unit (kg, l or pcs are never mixed)."""
    priced = [i for i in items if i.amount and i.amount_unit and i.line_total is not None]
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


def store_compare(groups: dict[int, list[ReceiptItem]], labels: dict[str, str]) -> list[dict]:
    out = []
    for items in groups.values():
        priced = _comparable(items)
        per_store = defaultdict(list)
        for i in priced:
            per_store[labels.get(_store_name(i.receipt.store), _store_name(i.receipt.store))].append(i)
        if len(per_store) < 2:
            continue
        avg = {s: _mean([_normal_unit(i) for i in its]) for s, its in per_store.items()}
        cheapest = min(avg, key=avg.get)
        saving = sum(max(_normal_unit(i) - avg[cheapest], 0) * float(i.amount)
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
        selectinload(ReceiptItem.product), selectinload(ReceiptItem.discounts),
        selectinload(ReceiptItem.receipt).selectinload(Receipt.store)), date_from, date_to)).all()
    receipts = db.scalars(_counted(select(Receipt).options(selectinload(Receipt.store), selectinload(Receipt.items)), date_from, date_to)).all()
    labels, groups = _store_labels(db), _by_product(items)
    return {'basket': basket(receipts, labels), 'weekdays': weekdays(receipts), 'store_compare': store_compare(groups, labels),
            'new_products': new_products(db, items, date_from, date_to)}


def _bucket(d: date, granularity: str) -> date:
    return d - timedelta(days=d.weekday()) if granularity == 'week' else d.replace(day=1)


def _prices(items: list[ReceiptItem]) -> dict:
    amount = sum(float(i.amount) for i in items)
    return {'normal': round(sum(normal_total(i) for i in items) / amount, 2),
            'paid': round(sum(float(i.paid_total or 0) for i in items) / amount, 2), 'purchases': len(items)}


@router.get('/prices')
def prices(category_id: str | None = None, product_ids: list[int] = Query([]), date_from: date | None = None,
           date_to: date | None = None, granularity: Literal['week', 'month'] = 'month', db: Session = Depends(get_db)):
    """Average price per kg, l or piece of a selection over time and per store: before and after discounts."""
    stmt = (select(ReceiptItem).join(Receipt).join(Product, Product.id == ReceiptItem.product_id)
            .where(ReceiptItem.type == 'product', Receipt.purchase_date.is_not(None))
            .options(selectinload(ReceiptItem.discounts), selectinload(ReceiptItem.receipt).selectinload(Receipt.store)))
    if product_ids:
        stmt = stmt.where(ReceiptItem.product_id.in_(product_ids))
    elif category_id:
        stmt = stmt.where(or_(Product.category_id == category_id, Product.category_id.like(category_id + '.%')))
    else:
        return {'unit': None, 'series': [], 'stores': [], 'products': 0, 'skipped': 0}
    items = db.scalars(_counted(stmt, date_from, date_to)).all()
    used = _comparable(items)
    by_bucket, by_store, labels = defaultdict(list), defaultdict(list), _store_labels(db)
    for i in used:
        by_bucket[_bucket(i.receipt.purchase_date, granularity)].append(i)
        by_store[labels.get(_store_name(i.receipt.store), _store_name(i.receipt.store))].append(i)
    return {'unit': used[0].amount_unit if used else None,
            'series': [{'bucket': b.isoformat(), **_prices(its)} for b, its in sorted(by_bucket.items())],
            'stores': sorted(({'store': s, **_prices(its)} for s, its in by_store.items()), key=lambda r: r['normal']),
            'products': len({i.product_id for i in used}), 'skipped': len(items) - len(used)}
