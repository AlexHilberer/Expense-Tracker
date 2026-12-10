"""Duplicate detection.
1 file:  identical file bytes (checked at upload)
2 tse:   same fiscal transaction (till serial + transaction number) -> same purchase, certain
3 fuzzy: same market + date + total, time within 2 minutes -> maybe "bought twice" -> ask the user
4 nodate: no date on the receipt -> same total (and store, or else the same lines) on any day -> ask the user
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .matching import normalize
from .models import Receipt, Store

NODATE_MIN_OVERLAP = 0.8
NODATE_MAX_CANDIDATES = 3


def _same_store(q, r: Receipt):
    """Same market (so OCR variants of a branch still match), else the same printed store."""
    if r.store is not None and r.store.market_id is not None:
        return q.join(Store, Store.id == Receipt.store_id).where(Store.market_id == r.store.market_id)
    return q.where(Receipt.store_id == r.store_id)


def _settled(r: Receipt, cand: Receipt) -> bool:
    """The user already said these two are separate purchases (on either receipt)."""
    return any(a.duplicate_resolution == 'bought_twice' and a.duplicate_of_id == b.id for a, b in ((r, cand), (cand, r)))


def find(db: Session, r: Receipt) -> tuple[Receipt | None, str | None]:
    others = select(Receipt).where(Receipt.id != r.id, Receipt.status != 'duplicate')
    if r.tse_transaction:
        q = others.where(Receipt.tse_transaction == r.tse_transaction)
        if r.tse_till_serial:
            q = q.where(Receipt.tse_till_serial == r.tse_till_serial)
        else:
            q = q.where(Receipt.purchase_date == r.purchase_date, Receipt.total == r.total)
        if hit := next((c for c in db.scalars(q.order_by(Receipt.id)) if not _settled(r, c)), None):
            return hit, 'tse'
    if r.purchase_date and r.total is not None:
        q = others.where(Receipt.purchase_date == r.purchase_date, Receipt.total == r.total)
        if r.store_id:
            q = _same_store(q, r)
        for cand in db.scalars(q.order_by(Receipt.id)):
            if _settled(r, cand):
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


def _lines(r: Receipt) -> set[str]:
    return {normalize(i.raw_text) for i in r.items if i.raw_text}


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(len(a | b), 1)


def nodate_candidates(db: Session, r: Receipt) -> list[Receipt]:
    """Possible earlier copies of a receipt whose date is unknown, best first (any day, any user)."""
    if r.purchase_date is not None or r.total is None:
        return []
    q = select(Receipt).where(Receipt.id != r.id, Receipt.status != 'duplicate', Receipt.total == r.total)
    if r.store_id:
        q = _same_store(q, r)
    mine = _lines(r)
    scored = [(_overlap(mine, _lines(c)), c) for c in db.scalars(q) if not _settled(r, c)]
    if not r.store_id:   # without a store the total alone is too weak
        scored = [(s, c) for s, c in scored if s >= NODATE_MIN_OVERLAP and len(c.items) == len(r.items)]
    scored.sort(key=lambda sc: (-sc[0], -sc[1].id))
    return [c for _, c in scored[:NODATE_MAX_CANDIDATES]]
