"""Duplicate detection (SYSTEM_SKETCH.md 10).
1 file:  identical file bytes (checked at upload)
2 tse:   same fiscal transaction (till serial + transaction number) -> same purchase, certain
3 fuzzy: same store + date + total, time within 2 minutes -> maybe "bought twice" -> ask the user
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Receipt


def find(db: Session, r: Receipt) -> tuple[Receipt | None, str | None]:
    others = select(Receipt).where(Receipt.id != r.id, Receipt.status != 'duplicate')
    if r.tse_transaction:
        q = others.where(Receipt.tse_transaction == r.tse_transaction)
        if r.tse_till_serial:
            q = q.where(Receipt.tse_till_serial == r.tse_till_serial)
        else:
            q = q.where(Receipt.purchase_date == r.purchase_date, Receipt.total == r.total)
        if hit := db.scalars(q.order_by(Receipt.id)).first():
            return hit, 'tse'
    if r.purchase_date and r.total is not None:
        q = others.where(Receipt.purchase_date == r.purchase_date, Receipt.total == r.total)
        if r.store_id:
            q = q.where(Receipt.store_id == r.store_id)
        for cand in db.scalars(q.order_by(Receipt.id)):
            if r.duplicate_resolution == 'bought_twice' and cand.id == r.duplicate_of_id:
                continue
            if r.tse_transaction and cand.tse_transaction and r.tse_transaction != cand.tse_transaction:
                continue   # different fiscal transactions = certainly two purchases
            if r.purchase_time is None or cand.purchase_time is None:
                return cand, 'fuzzy'
            a = datetime.combine(r.purchase_date, r.purchase_time)
            b = datetime.combine(cand.purchase_date, cand.purchase_time)
            if abs(a - b) <= timedelta(minutes=2):
                return cand, 'fuzzy'
    return None, None
