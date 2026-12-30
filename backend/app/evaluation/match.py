"""Asks the matching model again for a confirmed receipt, as it would see it the day the receipt arrived, and scores the answer."""
from difflib import SequenceMatcher

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import matching
from ..config import Settings
from ..models import Category, Product, ProductAlias, Receipt, ReceiptItem

SAME_NAME = 0.8   # a new product named like the confirmed one counts as the same product


def _hide(db: Session, receipt: Receipt):
    """Inside the savepoint: no alias for these texts, and no product or learned category that exists only because of this receipt."""
    norms = {matching.normalize(i.raw_text) for i in receipt.items}
    db.execute(delete(ProductAlias).where(ProductAlias.raw_norm.in_(norms)))
    own = {i.product_id for i in receipt.items if i.product_id}
    elsewhere = set(db.scalars(select(ReceiptItem.product_id).where(ReceiptItem.receipt_id != receipt.id, ReceiptItem.product_id.in_(own))))
    for i in receipt.items:
        i.product_id, i.match_source, i.match_confidence, i.needs_review = None, None, None, False
    db.flush()
    db.execute(delete(Product).where(Product.id.in_(own - elsewhere)))
    held = select(Product.category_id).where(Product.category_id.is_not(None))
    db.execute(delete(Category).where(Category.source != 'yaml', Category.id.not_in(held), Category.id.not_in(select(Category.parent_id).where(Category.parent_id.is_not(None)))))
    db.flush()


def replay(db: Session, settings: Settings, receipt_id: int) -> dict:
    """item id -> the model's product and category for every product line; the database is left unchanged."""
    receipt = db.get(Receipt, receipt_id)
    savepoint = db.begin_nested()
    try:
        _hide(db, receipt)
        top = db.scalar(select(func.coalesce(func.max(Product.id), 0)))
        stats = matching.match_receipt(db, settings, receipt)
        out = {}
        for i in receipt.items:
            if i.type == 'product' and i.product_id:
                out[i.id] = {'product_id': i.product_id, 'product': (p := db.get(Product, i.product_id)).name, 'category': p.category_id,
                             'confidence': i.match_confidence or 0.0, 'review': i.needs_review, 'is_new': i.product_id > top}
        usage = stats.get('usage') or {}
        return {'items': out, 'tokens': usage.get('input_tokens', 0) + usage.get('output_tokens', 0), 'rounds': usage.get('rounds', 0),
                'tool_calls': len(stats.get('explored') or [])}
    finally:
        savepoint.rollback()


def parents(db: Session) -> dict[str, str | None]:
    return dict(db.execute(select(Category.id, Category.parent_id)).all())


def _root(category: str | None, parent: dict) -> str | None:
    while category and parent.get(category):
        category = parent[category]
    return category


def score_item(gold: dict, pred: dict | None, parent: dict, elsewhere: set[int]) -> dict:
    """A line scores at the leaf, one level up, and at the top-level group; the product by id when it was already known."""
    if pred is None:
        return {'answered': False, 'leaf': False, 'parent': False, 'root': False, 'product': False}
    same_product = pred['product_id'] == gold['product_id'] if gold['product_id'] in elsewhere else \
        SequenceMatcher(None, pred['product'].lower(), gold['product'].lower()).ratio() >= SAME_NAME
    up = lambda c: parent.get(c) or c
    return {'answered': True, 'leaf': pred['category'] == gold['category'], 'parent': up(pred['category']) == up(gold['category']),
            'root': _root(pred['category'], parent) == _root(gold['category'], parent), 'product': same_product}
