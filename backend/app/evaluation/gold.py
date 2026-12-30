"""The reference: receipts the user has confirmed. Nothing is stored apart from the database itself."""
import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import matching, services
from ..models import Product, Receipt


def split_of(receipt_id: int) -> str:
    """A fixed part of the receipts is the test part; tune on dev only."""
    return 'test' if int(hashlib.sha256(f'receipt:{receipt_id}'.encode()).hexdigest(), 16) % 10 < 3 else 'dev'


def verified_receipts(db: Session) -> list[Receipt]:
    return list(db.scalars(select(Receipt).where(Receipt.verified.is_(True)).order_by(Receipt.id)))


def extraction_cases(db: Session) -> list[dict]:
    """Verified receipts with a stored reading: the rows the model saw and the final state the user left."""
    cases = []
    for r in verified_receipts(db):
        run = services.latest_run(db, r.id)
        if run and run.rows:
            cases.append({'receipt_id': r.id, 'split': split_of(r.id), 'run_id': run.id, 'upload_id': run.upload_id,
                          'truth': services.receipt_to_json(r)})
    return cases


def matching_cases(db: Session) -> list[dict]:
    """Product lines of verified receipts with the product and category the user left; `strong` = a person chose it."""
    cases = []
    for r in verified_receipts(db):
        items = []
        for i in r.items:
            product = db.get(Product, i.product_id) if i.product_id else None
            if i.type != 'product' or product is None:
                continue
            alias = matching._alias(db, matching.normalize(i.raw_text), matching.chain_of(r))
            items.append({'item_id': i.id, 'raw_text_len': len(i.raw_text), 'product_id': i.product_id, 'product': product.name,
                          'category': product.category_id,
                          'strong': i.match_source == 'user' or bool(alias and alias.source == 'user')})
        if items:
            cases.append({'receipt_id': r.id, 'split': split_of(r.id), 'items': items})
    return cases
