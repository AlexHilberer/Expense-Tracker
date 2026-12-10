"""raw article text -> generic product -> category.

Steps: 1) exact alias (store-specific, then global)  2) LLM batch per receipt that explores the catalog with tools:
it starts from the top-level categories and fuzzy-search candidates per line, then browses subtrees and searches
until it can reuse an existing product or create a new one. The prompt no longer grows with the catalog.
For a missing category it may propose a new leaf under an inner node (unconfirmed, the receipt goes to review).
Every decision is stored as an alias with source and confidence; user corrections become aliases with
confidence 1.0, so the next receipt matches without the LLM.
"""
import json
import re
from difflib import SequenceMatcher

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from . import quantities, taxonomy
from .config import Settings
from .extraction import llm
from .models import Category, Product, ProductAlias, Receipt, ReceiptItem

INSTRUCTIONS = """You map German receipt article texts to GENERIC products and categories for a personal spending tracker.

You get the top-level categories, fuzzy-search candidates per line ('#id name - category path') and three tools.
Explore the catalog step by step before you answer:
1. outline(category_id): the subcategories of a group, up to three levels deep, with product counts.
2. products(category_id): the products filed in ONE leaf (marked [leaf] in the outline).
3. search(query): products, learned receipt texts and categories similar to ONE product, for unclear lines and to
   double-check a candidate. Use a few generic words without store labels or brands ('KLC', 'K-Classic', 'JA!'):
   'Mozzarella', not a list of several products.
Outline the fitting groups first, then open the fitting leaves and their close neighbours, and search again with
expanded abbreviations or synonyms when nothing fits. Call several tools at once (one outline per fitting group,
one products per fitting leaf, one search per unclear line). Take as many steps as you need, then answer.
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
  fitting leaf always wins over a new one. parent_id: the most specific inner category
  (one with subcategories) it belongs under.
  name: a German shelf-style category name in the style of its siblings (plural where usual, '&' to pair close
  kinds), never a brand, a single product or a catch-all ('Sonstiges', 'Andere', 'Diverses'). Lines of the same new
  kind use the identical parent_id and name. Still set category to the closest existing leaf, and keep
  confidence below 0.8 so the user reviews the new category.
- base_unit: kg for things priced by weight or typically compared per kg, l for liquids, pcs otherwise.
- confidence 0..1: how sure you are about product AND category. Cryptic abbreviations you cannot resolve: < 0.6.
  A line that names only a counter, department or service and not the product ('Metzgerei Bedienung',
  'Frischetheke', 'Obst/Gemüse', 'Diverses'): < 0.6, the user says what it was.
  Even then give your best concrete guess - never a placeholder like 'Unbekanntes Produkt' or 'Haushaltsartikel'.
- pack_size + pack_unit: content of ONE pack as printed in the article text ('250g' -> 250 g, 'Kakao 1L' -> 1 l, '6ST' -> 6 pcs, '4x150g' -> 600 g, OCR-glued '300mlD' -> 300 ml). null if no size is printed - never guess from typical pack sizes."""


BIG_CHANGE_BELOW = 0.8   # name similarity; typos ('Kakoa' -> 'Kakao') stay above
RECATEGORIZE_BATCH = 150
MAX_ROUNDS = 8           # the last round has no tools, so the model must answer
CANDIDATES = 5
OUTLINE_LEVELS = 3
SIMILAR = 0.3            # pg_trgm similarity threshold for search hits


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


def _fn(name: str, description: str, properties: dict) -> dict:
    return {'type': 'function', 'name': name, 'description': description, 'strict': True,
            'parameters': {'type': 'object', 'additionalProperties': False, 'required': list(properties),
                           'properties': properties}}


TOOLS = [_fn('outline', "Step 1: a category's subcategories up to three levels deep, with product counts. '' = top level.",
             {'category_id': {'type': 'string'}}),
         _fn('products', 'Step 2: the products filed in one leaf category (from outline).',
             {'category_id': {'type': 'string'}}),
         _fn('search', 'Products, learned receipt texts and categories similar to ONE product query (German).',
             {'query': {'type': 'string'}})]


class Explorer:
    """The catalog as the matching LLM sees it: an outline first, then the products of chosen categories."""

    def __init__(self, db: Session):
        self.db, self.paths = db, taxonomy.paths(db)
        self.counts = dict(db.execute(select(Product.category_id, func.count()).group_by(Product.category_id)).all())
        self.children: dict[str | None, list[Category]] = {}
        for c in db.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.name)):
            self.children.setdefault(c.parent_id, []).append(c)

    def call(self, name: str, args: dict) -> dict:
        if name in ('outline', 'products'):
            return getattr(self, name)(args.get('category_id') or '')
        if name == 'search':
            return self.search(args.get('query') or '')
        return {'error': f'unknown tool {name}'}

    def outline(self, category_id: str, levels: int = OUTLINE_LEVELS) -> dict:
        parent = category_id or None
        if parent and parent not in self.paths:
            return {'error': f'unknown category {category_id}'}
        return {'path': self.paths.get(parent, 'top level'),
                'tree': '\n'.join('  ' * depth + f'{c.id}: {c.name}' + (f" ({', '.join(c.synonyms)})" if c.synonyms else '')
                                  + f' - {self._total(c.id)} products' + ('' if c.id in self.children else ' [leaf]')
                                  + ('' if c.confirmed else ' [new, unconfirmed]')
                                  for c, depth in self._subtree(parent) if depth < levels)}

    def products(self, category_id: str) -> dict:
        if category_id not in self.paths:
            return {'error': f'unknown category {category_id!r}; use an id from outline'}
        if category_id in self.children:
            return {'error': f'{category_id} is a group: call outline({category_id!r}) and open its fitting leaves'}
        found = self.db.scalars(select(Product).where(Product.category_id == category_id).order_by(Product.name))
        return {'path': self.paths[category_id], 'products': [f'#{p.id} {p.name}' for p in found]}

    def _subtree(self, parent: str | None) -> list[tuple[Category, int]]:
        out, stack = [], [(c, 0) for c in reversed(self.children.get(parent, []))]
        while stack:
            c, depth = stack.pop()
            out.append((c, depth))
            stack += [(k, depth + 1) for k in reversed(self.children.get(c.id, []))]
        return out

    def _total(self, cid: str) -> int:
        return self.counts.get(cid, 0) + sum(self._total(k.id) for k in self.children.get(cid, []))

    def similar_products(self, query: str, limit: int) -> list[Product]:
        q = normalize(query)
        by_name = func.greatest(func.word_similarity(q, func.lower(Product.name)),
                                func.word_similarity(func.lower(Product.name), q))
        by_alias = select(ProductAlias.product_id, func.max(func.similarity(ProductAlias.raw_norm, q)).label('score')) \
            .group_by(ProductAlias.product_id).subquery()
        score = func.greatest(by_name, func.coalesce(by_alias.c.score, 0))
        return self.db.scalars(select(Product).outerjoin(by_alias, by_alias.c.product_id == Product.id)
                               .where(score >= SIMILAR).order_by(score.desc(), Product.name).limit(limit)).all()

    def similar_categories(self, query: str, limit: int) -> list[Category]:
        like = f'%{query.strip()}%'
        return self.db.scalars(select(Category).where(Category.active.is_(True), or_(
            Category.name.ilike(like), cast(Category.synonyms, String).ilike(like),
            func.similarity(func.lower(Category.name), normalize(query)) >= SIMILAR)).limit(limit)).all()

    def search(self, query: str) -> dict:
        if len(query.strip()) < 2:
            return {'error': 'query too short'}
        return {'products': [self.product_line(p) for p in self.similar_products(query, 10)],
                'categories': [{'id': c.id, 'path': self.paths.get(c.id)} for c in self.similar_categories(query, 10)]}

    def product_line(self, p: Product) -> str:
        return f'#{p.id} {p.name} - {self.paths.get(p.category_id, "no category")}'


def _explore(db: Session, settings: Settings, text: str, schema: dict, stats: dict) -> dict:
    """Tool loop: the model browses and searches until it answers with the strict JSON `schema`."""
    explorer, items = Explorer(db), [{'role': 'user', 'content': text}]
    usage = {'model': settings.llm_model, 'input_tokens': 0, 'cached_input_tokens': 0, 'output_tokens': 0, 'rounds': 0}
    stats['usage'], stats['explored'] = usage, []
    for n in range(MAX_ROUNDS):
        res = llm.respond(settings, instructions=INSTRUCTIONS, input=items, schema=schema, name='products',
                          tools=TOOLS if n < MAX_ROUNDS - 1 else [])
        usage['rounds'] += 1
        u = res.get('usage') or {}
        usage['input_tokens'] += u.get('input_tokens', 0)
        usage['output_tokens'] += u.get('output_tokens', 0)
        usage['cached_input_tokens'] += (u.get('input_tokens_details') or {}).get('cached_tokens', 0)
        output = res.get('output') or []
        calls = [o for o in output if o.get('type') == 'function_call']
        if not calls:
            return json.loads(llm.output_text(output))
        items += output
        for c in calls:
            args = json.loads(c.get('arguments') or '{}')
            stats['explored'].append({'tool': c['name'], **args})
            items.append({'type': 'function_call_output', 'call_id': c['call_id'],
                          'output': json.dumps(explorer.call(c['name'], args), ensure_ascii=False)})
    raise RuntimeError(f'matching gave no answer after {MAX_ROUNDS} rounds')


def _prompt(db: Session, receipt: Receipt, todo: list[ReceiptItem]) -> str:
    explorer = Explorer(db)
    top = explorer.outline('', levels=1)['tree']
    candidates = [f'{i}: ' + ' | '.join(explorer.product_line(p) for p in explorer.similar_products(it.raw_text, CANDIDATES))
                  for i, it in enumerate(todo)]
    return ('Top-level categories (outline one to see its subcategories):\n' + top
            + '\n\nCandidates per line (fuzzy search, may be wrong or empty):\n' + '\n'.join(candidates)
            + f'\n\nStore: {receipt.store.name if receipt.store else "unknown"}\nLines:\n'
            + '\n'.join(f'{i}: {it.raw_text}' + (f' [{it.store_section}]' if it.store_section else '')
                        for i, it in enumerate(todo)))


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
        schema = _schema(sorted(taxonomy.leaves(db)), sorted(groups(db)))
        res = _explore(db, settings, _prompt(db, receipt, todo), schema, stats)
        known = {p.id: p for p in db.scalars(select(Product).where(
            Product.id.in_({r['product_id'] for r in res['items'] if r['product_id'] is not None})))}
        last_id = db.scalar(select(func.max(Product.id))) or 0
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
            stats['new' if product.id > last_id else 'reused'].append(product.name)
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
