"""raw article text -> generic product -> category.

Steps: 1) exact alias (store-specific, then global)  2) LLM batch per receipt with the product tree
(categories and the products already filed under them), so it reuses an existing product before creating one.
For a missing category it may propose a new leaf under an inner node (unconfirmed, the receipt goes to review).
Every decision is stored as an alias with source and confidence; user corrections become aliases with
confidence 1.0, so the next receipt matches without the LLM.
"""
import re
from difflib import SequenceMatcher

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import quantities, taxonomy
from .config import Settings
from .extraction import llm
from .models import Category, Product, ProductAlias, Receipt, ReceiptItem

INSTRUCTIONS = """You map German receipt article texts to GENERIC products and categories for a personal spending tracker.

You get the product tree: every category with the products already filed under it ('#id name').
Browse it first: look under the fitting category and its neighbours for the same generic product.
You may also CREATE a new product: when no existing product is the same generic thing, set product_id to null and
give the new product's name and category - that is a normal, expected answer, not a fallback. Never force an article
onto a product that merely sits in the same category ('Haribo Goldbären' is not 'Schokoriegel'; 'Tofu' is not 'Käse').

For each input line return:
- product_id: the id of an existing product when it is the same generic product, even if the receipt names a brand,
  scent, flavour or marketing variant that doesn't change what is bought ('Herren-Duschgel Fresh' -> existing
  'Duschgel'; 'Zahnpasta Original' -> existing 'Zahnpasta'). null (create a new product) if nothing in the tree is the same generic product.
- product: the existing product's name when product_id is set, else a new generic German product name WITHOUT brand, store label or pack-size marketing, but keep what makes prices comparable (fat level, variety, organic): 'Weihenstephan Kakao 1L' -> 'Kakao'; 'JA! H-MILCH 1,5% 1L' -> 'H-Milch 1,5%'; 'Bio BB NL Eier 6ST' -> 'Bio-Eier'; 'Dan. Act. Dr.Me Van.' -> 'Probiotischer Joghurtdrink Vanille'. Use correct German spelling and capitalisation. Expand receipt abbreviations.
- Keep genuinely different products apart (fat level, organic, different kind): 'H-Milch 1,5%' is not 'Vollmilch'.
- category: the existing product's category when product_id is set, else the most specific fitting category id.
- new_category: null in almost every case. The tree is the shared catalog; it may grow, but only for a real gap.
  Propose {parent_id, name} ONLY for a new product when no leaf is the same KIND of product - a close neighbour
  is not enough to force it in ('Kürbispüree' does not belong in 'Babynahrung' unless it is baby food), but a
  fitting leaf always wins over a new one. parent_id: the most specific group from 'Groups' it belongs under.
  name: a German shelf-style category name in the style of its siblings (plural where usual, '&' to pair close
  kinds), never a brand, a single product or a catch-all ('Sonstiges', 'Andere', 'Diverses'). Lines of the same new
  kind use the identical parent_id and name. Still set category to the closest existing leaf, and keep
  confidence below 0.8 so the user reviews the new category.
- base_unit: kg for things priced by weight or typically compared per kg, l for liquids, pcs otherwise.
- confidence 0..1: how sure you are about product AND category. Cryptic abbreviations you cannot resolve: < 0.6.
  Even then give your best concrete guess - never a placeholder like 'Unbekanntes Produkt' or 'Haushaltsartikel'.
- pack_size + pack_unit: content of ONE pack as printed in the article text ('250g' -> 250 g, 'Kakao 1L' -> 1 l, '6ST' -> 6 pcs, '4x150g' -> 600 g, OCR-glued '300mlD' -> 300 ml). null if no size is printed - never guess from typical pack sizes."""


BIG_CHANGE_BELOW = 0.8   # name similarity; typos ('Kakoa' -> 'Kakao') stay above
RECATEGORIZE_BATCH = 150


def big_change(old: str | None, new: str | None) -> bool:
    """A rename that changes what the product is, not just its spelling: its learned texts stay under review."""
    if not old or not new:
        return False
    return SequenceMatcher(None, normalize(old), normalize(new)).ratio() < BIG_CHANGE_BELOW


def chain_of(receipt: Receipt) -> str:
    """The store chain aliases are keyed by ('' = not detected)."""
    return (receipt.store.chain if receipt.store else None) or ''


def normalize(raw: str) -> str:
    return re.sub(r'\s+', ' ', raw or '').strip().lower()


def _schema(category_ids: list[str], group_ids: list[str]) -> dict:
    return {'type': 'object', 'additionalProperties': False, 'required': ['items'], 'properties': {'items': {
        'type': 'array', 'items': {'type': 'object', 'additionalProperties': False,
                                   'required': ['index', 'product_id', 'product', 'category', 'new_category', 'base_unit',
                                                'confidence', 'pack_size', 'pack_unit'],
                                   'properties': {'index': {'type': 'integer'},
                                                  'product_id': {'type': ['integer', 'null']},
                                                  'product': {'type': 'string'},
                                                  'category': {'type': 'string', 'enum': category_ids},
                                                  'new_category': {'anyOf': [{'type': 'null'}, {
                                                      'type': 'object', 'additionalProperties': False,
                                                      'required': ['parent_id', 'name'],
                                                      'properties': {'parent_id': {'type': 'string', 'enum': group_ids},
                                                                     'name': {'type': 'string'}}}]},
                                                  'base_unit': {'type': 'string', 'enum': ['kg', 'l', 'pcs']},
                                                  'confidence': {'type': 'number'},
                                                  'pack_size': {'type': ['number', 'null']},
                                                  'pack_unit': {'type': ['string', 'null'],
                                                                'enum': ['g', 'kg', 'ml', 'l', 'pcs', None]}}}}}}


def _alias(db: Session, raw_norm: str, chain: str) -> ProductAlias | None:
    for c in ([chain, ''] if chain else ['']):
        a = db.scalar(select(ProductAlias).where(ProductAlias.raw_norm == raw_norm, ProductAlias.chain == c))
        if a:
            return a
    return None


def get_or_create_product(db: Session, name: str, category_id: str | None, base_unit: str | None,
                          source: str) -> Product:
    p = db.scalar(select(Product).where(func.lower(Product.name) == name.strip().lower()))
    if p is None:
        p = Product(name=name.strip(), category_id=category_id, base_unit=base_unit, source=source,
                    confirmed=source == 'user')
        db.add(p)
        db.flush()
    return p


def set_alias(db: Session, raw_text: str, chain: str, product: Product, source: str, confidence: float,
              pack: tuple | None = None, pack_source: str | None = None):
    raw_norm = normalize(raw_text)
    a = db.scalar(select(ProductAlias).where(ProductAlias.raw_norm == raw_norm, ProductAlias.chain == chain))
    if a is None:
        a = ProductAlias(raw_norm=raw_norm, chain=chain, product_id=product.id, source=source, confidence=confidence)
        db.add(a)
    elif source == 'user' or a.source != 'user':   # never let the LLM overwrite a user decision
        a.product_id, a.source, a.confidence = product.id, source, confidence
    if pack and a.pack_source != 'user':
        a.pack_size, a.pack_unit, a.pack_source = pack[0], pack[1], pack_source
    return a


def apply_quantities(item: ReceiptItem, pack: tuple | None, source: str | None):
    """Pack priority: user > printed in text > remembered/LLM."""
    if item.pack_source == 'user':
        pack, source = (item.pack_size, item.pack_unit), 'user'
    elif source == 'user' and pack:
        pass
    elif (printed := quantities.parse_pack(item.raw_text)):
        pack, source = printed, 'text'
    if not pack or pack[0] is None:
        pack, source = None, None
    item.pack_size, item.pack_unit, item.pack_source = (pack[0], pack[1], source) if pack else (None, None, None)
    q = quantities.compute(item.quantity, item.unit, item.paid_total, pack)
    item.count, item.amount, item.amount_unit = q['count'], q['amount'], q['amount_unit']
    item.unit_price_normalized = q['unit_price_normalized']


def groups(db: Session) -> dict[str, str]:
    """Inner nodes: the places a new leaf may go (a new leaf never goes under a leaf, which may hold products)."""
    leaves = taxonomy.leaves(db)
    return {cid: p for cid, p in taxonomy.paths(db).items() if cid not in leaves}


def product_tree(cat_paths: dict[str, str], products) -> str:
    by_cat: dict[str | None, list[Product]] = {}
    for p in products:
        by_cat.setdefault(p.category_id if p.category_id in cat_paths else None, []).append(p)
    out = []
    for cid, path in sorted(cat_paths.items()):
        out.append(f'{cid}: {path}')
        out += [f'  #{p.id} {p.name}' for p in by_cat.get(cid, [])]
    if by_cat.get(None):
        out += ['(no category)'] + [f'  #{p.id} {p.name}' for p in by_cat[None]]
    return '\n'.join(out)


def match_receipt(db: Session, settings: Settings, receipt: Receipt) -> dict:
    chain = chain_of(receipt)
    todo, stats = [], {'alias': 0, 'llm': 0, 'review': 0, 'usage': None, 'reused': [], 'new': [], 'new_categories': []}
    for item in receipt.items:
        if item.type != 'product':
            continue
        a = _alias(db, normalize(item.raw_text), chain)
        apply_quantities(item, (a.pack_size, a.pack_unit) if a and a.pack_size else None, a and a.pack_source)
        if item.match_source == 'user':
            continue
        if a:
            item.product_id, item.match_confidence = a.product_id, a.confidence
            item.match_source = 'alias_check' if a.always_review else 'alias'
            item.needs_review = a.confidence < settings.match_auto_threshold or a.always_review
            stats['alias'] += 1
        else:
            todo.append(item)
    if todo:
        cat_paths, group_paths = taxonomy.leaves(db), groups(db)
        known = {p.id: p for p in db.scalars(select(Product).order_by(Product.name))}
        text = ('Product tree:\n' + product_tree(cat_paths, known.values())
                + '\n\nGroups (parent_id for new_category only):\n'
                + '\n'.join(f'{cid}: {path}' for cid, path in sorted(group_paths.items()))
                + f'\n\nStore: {receipt.store.name if receipt.store else "unknown"}\nLines:\n'
                + '\n'.join(f'{i}: {it.raw_text}' + (f' [{it.store_section}]' if it.store_section else '')
                            for i, it in enumerate(todo)))
        res, usage = llm.structured(settings, instructions=INSTRUCTIONS, name='products',
                                    schema=_schema(sorted(cat_paths), sorted(group_paths)),
                                    content=[{'type': 'input_text', 'text': text}])
        stats['usage'] = usage
        for r in res['items']:
            if not 0 <= r['index'] < len(todo):
                continue
            item = todo[r['index']]
            category, made = r['category'], None
            if r['product_id'] not in known and r.get('new_category'):
                made = new_category(db, r['new_category'], stats)
                category = made.id if made else category
            product = known.get(r['product_id']) or get_or_create_product(db, r['product'], category,
                                                                           r['base_unit'], 'llm')
            stats['reused' if product.id in known else 'new'].append(product.name)
            conf = max(0.0, min(1.0, float(r['confidence'])))
            item.product_id, item.match_source, item.match_confidence = product.id, 'llm', conf
            item.needs_review = conf < settings.match_auto_threshold or bool(made and not made.confirmed)
            llm_pack = quantities.to_base(r['pack_size'], r['pack_unit'])
            printed = quantities.parse_pack(item.raw_text)
            set_alias(db, item.raw_text, chain, product, 'llm', conf, printed or llm_pack,
                      'text' if printed else 'llm')
            if item.pack_source is None:
                apply_quantities(item, llm_pack, 'llm')
            stats['llm'] += 1
    stats['review'] = sum(1 for i in receipt.items if i.needs_review)
    db.flush()
    return stats


def new_category(db: Session, proposal: dict, stats: dict) -> Category | None:
    """An LLM-proposed leaf, unconfirmed until the user files a product there; refused names fall back to `category`."""
    try:
        c = taxonomy.create_category(db, proposal['parent_id'], proposal['name'], source='llm')
    except ValueError as e:
        stats['new_categories'].append({'refused': proposal, 'reason': str(e)})
        return None
    if not any(x.get('id') == c.id for x in stats['new_categories']):
        stats['new_categories'].append({'id': c.id, 'name': c.name, 'parent_id': c.parent_id})
    return c


RECATEGORIZE = """You sort generic German grocery/household products into a category tree for a personal spending tracker.
For each product return the id of the most specific fitting category from the list (only these ids exist)."""


def recategorize(db: Session, settings: Settings) -> list[tuple[str, str | None, str]]:
    """After the taxonomy changed: the LLM re-files every product the user hasn't confirmed (and any left in a non-leaf)."""
    leaves = taxonomy.leaves(db)
    products = [p for p in db.scalars(select(Product).order_by(Product.id))
                if not p.confirmed or p.category_id not in leaves]
    schema = {'type': 'object', 'additionalProperties': False, 'required': ['items'], 'properties': {'items': {
        'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['id', 'category'],
                                   'properties': {'id': {'type': 'integer'},
                                                  'category': {'type': 'string', 'enum': sorted(leaves)}}}}}}
    changes = []
    batch = RECATEGORIZE_BATCH
    for start in range(0, len(products), batch):
        chunk = {p.id: p for p in products[start:start + batch]}
        text = ('Categories:\n' + '\n'.join(f'{cid}: {path}' for cid, path in sorted(leaves.items()))
                + '\n\nProducts:\n' + '\n'.join(f'{p.id}: {p.name}' for p in chunk.values()))
        res, _ = llm.structured(settings, instructions=RECATEGORIZE, name='recategorize', schema=schema,
                                content=[{'type': 'input_text', 'text': text}])
        for r in res['items']:
            p = chunk.get(r['id'])
            if p is not None and r['category'] != p.category_id:
                changes.append((p.name, p.category_id, r['category']))
                p.category_id = r['category']
    db.commit()
    return changes
