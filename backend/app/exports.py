"""CSV export of the analysis under /api/export/{level}: positions, receipts, products, categories.

Excel-friendly for German locales: UTF-8 with BOM, ';' as delimiter, decimal comma. Same counting rules as stats.
"""
import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .auth import require_user
from . import taxonomy
from .db import get_db
from .models import Receipt, ReceiptItem
from .stats import SPECIAL, _counted, _store_labels, _store_name

router = APIRouter(prefix='/api/export', dependencies=[Depends(require_user)])
Level = Literal['items', 'receipts', 'products', 'categories']
STATUS = {'done': 'fertig', 'needs_review': 'zu prüfen', 'duplicate': 'Duplikat'}


def _num(value, places: int = 2) -> str:
    if value is None:
        return ''
    return f'{Decimal(str(value)):.{places}f}'.replace('.', ',')


def _csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=';', lineterminator='\r\n')
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue().encode('utf-8-sig')


def _items(db: Session, date_from, date_to):
    stmt = (select(ReceiptItem).join(Receipt).options(selectinload(ReceiptItem.product), selectinload(ReceiptItem.receipt).selectinload(Receipt.store))
            .order_by(Receipt.purchase_date, Receipt.id, ReceiptItem.position))
    return db.scalars(_counted(stmt, date_from, date_to)).all()


def _category_of(item: ReceiptItem, paths: dict[str, str]) -> str:
    if item.type in ('deposit', 'deposit_return'):
        return SPECIAL['_deposit']
    cid = item.product.category_id if item.product else None
    return paths.get(cid) if cid in paths else SPECIAL['_unmatched']


def build(db: Session, level: str, date_from: date | None, date_to: date | None) -> bytes:
    paths, labels = taxonomy.paths(db), _store_labels(db)
    if level == 'receipts':
        rs = db.scalars(_counted(select(Receipt).options(selectinload(Receipt.store), selectinload(Receipt.items))
                                 .order_by(Receipt.purchase_date, Receipt.id), date_from, date_to)).all()
        return _csv(['Datum', 'Markt', 'Summe in EUR', 'Positionen', 'Status', 'Beleg-ID'],
                    [[r.purchase_date, labels.get(_store_name(r.store), _store_name(r.store)), _num(r.total), len(r.items), STATUS.get(r.status, r.status), r.id] for r in rs])
    items = _items(db, date_from, date_to)
    if level == 'items':
        rows = [[i.receipt.purchase_date, labels.get(_store_name(i.receipt.store), _store_name(i.receipt.store)), i.raw_text,
                 i.product.name if i.product else '', _category_of(i, paths), i.type, _num(i.count, 3), _num(i.amount, 3), i.amount_unit or '',
                 _num(i.line_total), _num(i.paid_total), _num(i.unit_price_normalized), i.receipt_id] for i in items]
        return _csv(['Datum', 'Markt', 'Artikel (wie gedruckt)', 'Produkt', 'Kategorie', 'Typ', 'Anzahl', 'Menge', 'Einheit',
                     'Listenpreis in EUR', 'Bezahlt in EUR', 'Preis pro Einheit in EUR', 'Beleg-ID'], rows)
    groups: dict[str, dict] = defaultdict(lambda: {'n': 0, 'spent': Decimal(0), 'amount': defaultdict(Decimal), 'dates': []})
    for i in items:
        key = (i.product.name if i.product else '(ohne Produkt)') if level == 'products' else _category_of(i, paths)
        g = groups[key]
        g['n'] += 1
        g['spent'] += i.paid_total or 0
        if i.amount is not None and i.amount_unit:
            g['amount'][i.amount_unit] += i.amount
        if i.receipt.purchase_date:
            g['dates'].append(i.receipt.purchase_date)
        g.setdefault('category', _category_of(i, paths))
    ordered = sorted(groups.items(), key=lambda kv: -kv[1]['spent'])
    if level == 'categories':
        return _csv(['Kategorie', 'Positionen', 'Ausgaben in EUR'], [[k, g['n'], _num(g['spent'])] for k, g in ordered])
    rows = []
    for name, g in ordered:
        unit, amount = max(g['amount'].items(), key=lambda kv: kv[1], default=('', None))
        per_unit = g['spent'] / amount if amount else None
        rows.append([name, g['category'], g['n'], _num(g['spent']), _num(amount, 3), unit, _num(per_unit),
                     min(g['dates'], default=''), max(g['dates'], default='')])
    return _csv(['Produkt', 'Kategorie', 'Positionen', 'Ausgaben in EUR', 'Menge', 'Einheit', 'Ø Preis pro Einheit in EUR', 'Erster Kauf', 'Letzter Kauf'], rows)


@router.get('/{level}')
def export(level: Level, date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    name = f'ausgaben-{level}-{date_from or "anfang"}_{date_to or "heute"}.csv'
    return Response(build(db, level, date_from, date_to), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{name}"'})
