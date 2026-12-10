"""Spending statistics under /api/stats (dashboard and analysis)."""
from collections import defaultdict
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import Session, selectinload

from .auth import require_user
from .db import get_db
from .models import Category, ItemDiscount, Product, Receipt, ReceiptItem, Store

router = APIRouter(prefix='/api/stats', dependencies=[Depends(require_user)])
SPECIAL = {'_deposit': 'Pfand (Saldo)', '_unmatched': 'Noch nicht zugeordnet'}


def _counted(stmt, date_from, date_to):
    # confirmed duplicates never count; suspected ones only once resolved as "bought twice"
    stmt = stmt.where(Receipt.status != 'duplicate',
                      or_(Receipt.duplicate_of_id.is_(None), Receipt.duplicate_resolution == 'bought_twice'))
    if date_from:
        stmt = stmt.where(Receipt.purchase_date >= date_from)
    if date_to:
        stmt = stmt.where(Receipt.purchase_date <= date_to)
    return stmt


def _group_key(cats: dict, parent: str | None, cid: str | None, item_type: str) -> str | None:
    """The child of `parent` that a line counts towards (None: outside `parent`)."""
    if parent is None and item_type in ('deposit', 'deposit_return'):
        return '_deposit'
    if parent is None and cid is None:
        return '_unmatched'
    if parent is not None and cid == parent:
        return parent                      # assigned directly to the parent node
    if parent is not None and not (cid and cid.startswith(parent + '.')):
        return None
    while cid and cats.get(cid) and cats[cid].parent_id != parent:
        cid = cats[cid].parent_id
    return cid if cid and cats.get(cid) else None


def _selected_key(cats: dict, selected: set[str], cid: str | None, item_type: str) -> str | None:
    """The deepest selected node at or above a line's category (None: not selected)."""
    if item_type in ('deposit', 'deposit_return'):
        return '_deposit' if '_deposit' in selected else None
    if cid is None:
        return '_unmatched' if '_unmatched' in selected else None
    while cid and cid not in selected:
        cid = cats[cid].parent_id if cats.get(cid) else None
    return cid


def _store_name(s: Store | None) -> str:
    return (s.chain or s.name) if s else 'unbekannt'


def _store_labels(db: Session) -> dict[str, str]:
    """Display name per chain key: the shortest printed name ('LIDL', not 'lidl')."""
    rows = db.execute(select(func.coalesce(Store.chain, Store.name), func.min(Store.name))
                      .group_by(func.coalesce(Store.chain, Store.name))).all()
    return {k: n for k, n in rows} | {'unbekannt': 'Unbekannter Markt'}


@router.get('/overview')
def overview(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    rs = db.scalars(_counted(select(Receipt).options(selectinload(Receipt.store)), date_from, date_to)).all()
    by_month, by_store = defaultdict(float), defaultdict(float)
    for r in rs:
        if r.total is None:
            continue
        by_month[r.purchase_date.strftime('%Y-%m') if r.purchase_date else 'unknown'] += float(r.total)
        by_store[_store_name(r.store)] += float(r.total)
    disc = db.execute(_counted(
        select(func.count(), func.coalesce(func.sum(ReceiptItem.line_total - ReceiptItem.paid_total), 0))
        .select_from(ReceiptItem).join(Receipt).where(ReceiptItem.paid_total < ReceiptItem.line_total),
        date_from, date_to)).one()
    by_kind = db.execute(_counted(
        select(ItemDiscount.kind, func.count(), func.sum(ItemDiscount.amount)).join(ReceiptItem).join(Receipt)
        .where(ItemDiscount.already_included.is_(False)).group_by(ItemDiscount.kind), date_from, date_to)).all()
    labels = _store_labels(db)
    return {'receipts': len(rs), 'total': round(sum(float(r.total or 0) for r in rs), 2),
            'to_review': db.scalar(select(func.count()).select_from(Receipt).where(Receipt.status == 'needs_review')),
            'by_month': [{'month': k, 'total': round(v, 2)} for k, v in sorted(by_month.items())],
            'by_store': [{'store': labels.get(k, k), 'key': k, 'total': round(v, 2)}
                         for k, v in sorted(by_store.items(), key=lambda x: -x[1])],
            'discounts': {'items': disc[0], 'saved': round(float(disc[1]), 2),
                          'by_kind': [{'kind': k, 'count': n, 'amount': round(-float(a or 0), 2)}
                                      for k, n, a in by_kind]}}


@router.get('/categories')
def spending_by_category(parent: str | None = None, date_from: date | None = None, date_to: date | None = None,
                         db: Session = Depends(get_db)):
    """Drill-down: sums of paid prices grouped by the children of `parent` (top level if None)."""
    cats = {c.id: c for c in db.scalars(select(Category))}
    rows = db.execute(_counted(
        select(Product.category_id, ReceiptItem.type, func.sum(ReceiptItem.paid_total), func.count())
        .select_from(ReceiptItem).join(Receipt).outerjoin(Product, Product.id == ReceiptItem.product_id)
        .group_by(Product.category_id, ReceiptItem.type), date_from, date_to)).all()
    groups = defaultdict(lambda: [0.0, 0])
    for cid, typ, total, n in rows:
        if key := _group_key(cats, parent, cid, typ):
            groups[key][0] += float(total or 0)
            groups[key][1] += n
    return [{'id': k, 'name': SPECIAL.get(k) or cats[k].name, 'total': round(v[0], 2), 'items': v[1],
             'has_children': any(c.parent_id == k for c in cats.values())}
            for k, v in sorted(groups.items(), key=lambda x: -x[1][0])]


@router.get('/category-items')
def category_items(category_id: str | None = None, date_from: date | None = None, date_to: date | None = None,
                   limit: int = 50, db: Session = Depends(get_db)):
    """Products of a category (incl. sub-categories) with totals; without a category: top products overall."""
    stmt = (select(Product.id, Product.name, func.sum(ReceiptItem.paid_total), func.count(),
                   func.sum(ReceiptItem.amount), func.min(ReceiptItem.amount_unit), func.max(ReceiptItem.amount_unit))
            .select_from(ReceiptItem).join(Receipt).join(Product, Product.id == ReceiptItem.product_id)
            .group_by(Product.id, Product.name).order_by(func.sum(ReceiptItem.paid_total).desc()).limit(limit))
    if category_id:
        stmt = stmt.where(or_(Product.category_id == category_id, Product.category_id.like(category_id + '.%')))
    rows = db.execute(_counted(stmt, date_from, date_to)).all()
    return [{'product_id': i, 'name': n, 'total': round(float(t or 0), 2), 'items': c,
             'amount': round(float(a or 0), 3) if u1 == u2 else None, 'amount_unit': u1 if u1 == u2 else None}
            for i, n, t, c, a, u1, u2 in rows]


@router.get('/timeseries')
def timeseries(date_from: date | None = None, date_to: date | None = None,
               granularity: Literal['day', 'week', 'month'] = 'day',
               by: Literal['none', 'category', 'store'] = 'none', categories: list[str] = Query([]),
               db: Session = Depends(get_db)):
    """Spending per time bucket (bucket = first day), split by top-level or the chosen categories, or by store."""
    bucket = func.date_trunc(granularity, Receipt.purchase_date).label('bucket')
    if by == 'category':
        cats = {c.id: c for c in db.scalars(select(Category))}
        rows = db.execute(_counted(
            select(bucket, Product.category_id, ReceiptItem.type, func.sum(ReceiptItem.paid_total))
            .select_from(ReceiptItem).join(Receipt).outerjoin(Product, Product.id == ReceiptItem.product_id)
            .where(Receipt.purchase_date.is_not(None))
            .group_by(bucket, Product.category_id, ReceiptItem.type), date_from, date_to)).all()
        sums = defaultdict(float)
        for b, cid, typ, total in rows:
            key = _selected_key(cats, set(categories), cid, typ) if categories else _group_key(cats, None, cid, typ)
            if key:
                sums[(b, key)] += float(total or 0)
        names = {k: SPECIAL.get(k) or cats[k].name for _, k in sums}
    else:
        key_col = func.coalesce(Store.chain, Store.name, 'unbekannt') if by == 'store' else literal('total')
        rows = db.execute(_counted(
            select(bucket, key_col, func.sum(Receipt.total)).select_from(Receipt).outerjoin(Store)
            .where(Receipt.purchase_date.is_not(None)).group_by(bucket, key_col), date_from, date_to)).all()
        sums = {(b, k): float(t or 0) for b, k, t in rows}
        labels = _store_labels(db)
        names = {k: 'Ausgaben' if by == 'none' else labels.get(k, k) for _, k in sums}
    return [{'bucket': b.date().isoformat(), 'key': k, 'name': names[k], 'total': round(t, 2)}
            for (b, k), t in sorted(sums.items(), key=lambda x: (x[0][0], -x[1]))]
