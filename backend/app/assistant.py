"""Catalog assistant: a chat that knows the whole category tree and the products, and proposes catalog changes.

Harness: server-side tool loop over the Responses API. Read tools run directly; write tools are only checked and
returned as proposals, which the user applies (all or nothing) via /api/assistant/apply. The model never writes
and cannot delete. The client sends the visible conversation each time (stateless, no chat table).
"""
import json

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from . import services, taxonomy
from .auth import require_user
from .config import get_settings
from .db import get_db
from .extraction import llm
from .matching import big_change, normalize
from .models import Category, Market, Product, ProductAlias, Receipt, ReceiptItem, Store
from .stats import store_label

router = APIRouter(prefix='/api/assistant', dependencies=[Depends(require_user)])

MAX_ROUNDS = 8
MAX_MESSAGES = 30
MAX_TEXT = 2000
REVIEW_NOTE = ' · künftige Bons damit kommen zur Prüfung'

INSTRUCTIONS = """Du bist der Katalog-Assistent eines privaten Haushaltsbuchs (Kassenbons aus deutschen Supermärkten,
Drogerien usw.). Du pflegst den gemeinsamen Katalog: Kategorienbaum -> generische Produkte -> Bon-Texte (Aliase).

Regeln des Katalogs:
- Produkte sind GENERISCH, ohne Marke, Händlerlabel oder Packungsgröße, aber mit dem, was Preise vergleichbar macht
  (Fettstufe, Sorte, Bio): 'JA! H-MILCH 1,5% 1L' -> 'H-Milch 1,5%'. Korrekte deutsche Schreibweise.
- Produkte liegen NUR in Blatt-Kategorien (Kategorien ohne Unterkategorie).
- Eine neue Kategorie nur für eine echte Lücke: erst den Baum und die Geschwister prüfen; ein passendes Blatt geht vor.
  Name im Stil der Geschwister (Plural wo üblich, '&' für nahe Arten), nie eine Marke, nie ein Sammelbecken
  ('Sonstiges', 'Andere', 'Diverses'). So tief wie möglich unter dem passendsten Elternknoten.
- Ein bestehendes Produkt umbenennen auf den Namen eines anderen Produkts führt beide zusammen (alle Käufe wandern).

Arbeitsweise:
- Prüfe mit den Lese-Werkzeugen, was es schon gibt (search_catalog, list_category, product_details), bevor du etwas
  vorschlägst. Erfinde keine IDs.
- Änderungen machst du NUR über die Vorschlags-Werkzeuge (propose_*). Sie ändern nichts sofort; der Nutzer sieht sie
  als Karten und übernimmt sie mit einem Tipp. Spätere Vorschläge dürfen die ID einer vorgeschlagenen neuen Kategorie
  verwenden. Ein Werkzeug-Fehler sagt dir, was falsch war: korrigiere und versuche es erneut.
- Sagt der Nutzer, was ein Artikel wirklich ist oder wie ein Produkt heißen soll, entscheide zuerst:
  a) Das PRODUKT heißt falsch (falscher oder ungenauer Name, z. B. 'Babybrei' ist eigentlich 'Kürbispüree', 'nenn es
     X') -> propose_edit_product mit dem neuen Namen (und ggf. neuer Kategorie) für das aktuelle Produkt. Das
     benennt es für alle seine Käufe um. Das ist der Normalfall, wenn alle Käufe des Produkts dasselbe sind (siehe
     Kontext: Käufe und Bon-Texte des Produkts).
  b) Nur DIESE Bon-Zeile gehört zu einem anderen Produkt (falsch zugeordnet, das Produkt selbst ist richtig benannt)
     -> propose_assign_item mit dem richtigen (bestehenden oder neuen) Produkt.
  Im Zweifel a). Gibt es den neuen Namen schon als Produkt, führt a) beide zusammen: sag das dazu.
- Ist etwas unklar, frag kurz nach. Antworte kurz, freundlich und auf Deutsch, als reiner Text ohne Markdown und ohne IDs."""


def _fn(name: str, description: str, properties: dict) -> dict:
    return {'type': 'function', 'name': name, 'description': description, 'strict': True,
            'parameters': {'type': 'object', 'additionalProperties': False, 'required': list(properties),
                           'properties': properties}}


STR, INT = {'type': 'string'}, {'type': 'integer'}
NULL_STR = {'type': ['string', 'null']}
TOOLS = [
    _fn('search_catalog', 'Sucht Kategorien (Name, Synonyme) und Produkte (Name, Bon-Texte).', {'query': STR}),
    _fn('list_category', 'Unterkategorien und Produkte einer Kategorie.', {'category_id': STR}),
    _fn('product_details', 'Ein Produkt: Kategorie, Käufe, Bon-Texte, Märkte, Preisspanne.', {'product_id': INT}),
    _fn('propose_create_category', 'Schlägt eine neue Kategorie vor. Gibt die künftige ID zurück.',
        {'parent_id': STR, 'name': STR, 'synonyms': {'type': 'array', 'items': STR}}),
    _fn('propose_assign_item', 'Schlägt vor, eine Bon-Zeile einem (neuen oder bestehenden) Produkt in einer '
        'Blatt-Kategorie zuzuordnen. Lernt den Bon-Text für künftige Bons.',
        {'item_id': INT, 'product_name': STR, 'category_id': STR}),
    _fn('propose_edit_product', 'Schlägt vor, ein Produkt umzubenennen und/oder zu verschieben (null = unverändert).',
        {'product_id': INT, 'name': NULL_STR, 'category_id': NULL_STR}),
    _fn('propose_rename_category', 'Schlägt einen neuen Namen für eine Kategorie vor.', {'category_id': STR, 'name': STR}),
]


# ---------------------------------------------------------------- catalog views for the model
def _counts(db: Session) -> dict[str, int]:
    return dict(db.execute(select(Product.category_id, func.count()).group_by(Product.category_id)).all())


def catalog_text(db: Session) -> str:
    paths, leaves, counts = taxonomy.paths(db), taxonomy.leaves(db), _counts(db)
    cats = {c.id: c for c in db.scalars(select(Category).where(Category.active.is_(True)))}
    out = []
    for cid in sorted(paths, key=lambda c: paths[c]):
        c = cats[cid]
        bits = [f'{cid}: {paths[cid]}']
        if c.synonyms:
            bits.append(f"(auch: {', '.join(c.synonyms)})")
        bits.append(f'[{counts.get(cid, 0)} Produkte]' if cid in leaves else '[Gruppe]')
        if not c.confirmed:
            bits.append('[neu, unbestätigt]')
        out.append(' '.join(bits))
    return '\n'.join(out)


def _item(db: Session, item_id: int) -> ReceiptItem | None:
    return db.get(ReceiptItem, item_id)


def context_text(db: Session, context: dict) -> str:
    paths = taxonomy.paths(db)
    if (iid := context.get('item_id')) and (item := _item(db, iid)):
        r = item.receipt
        p = item.product
        line = (f'Kontext: Bon-Zeile item_id={item.id} "{item.raw_text}" · {store_label(r.store)}'
                f' · {r.purchase_date or "ohne Datum"} · {item.paid_total} €')
        return line + (f'\nAktuelles Produkt der Zeile: {_product_text(db, p, paths)}' if p else ' · noch kein Produkt')
    if (pid := context.get('product_id')) and (p := db.get(Product, pid)):
        return f'Kontext: {_product_text(db, p, paths)}'
    if (cid := context.get('category_id')) and cid in paths:
        return f'Kontext: der Nutzer schaut gerade auf die Kategorie {cid}: {paths[cid]}'
    return 'Kontext: keiner (allgemeine Katalogfrage)'


def _product_text(db: Session, p: Product, paths: dict) -> str:
    purchases = db.scalar(select(func.count(ReceiptItem.id)).where(ReceiptItem.product_id == p.id))
    texts = db.scalars(select(ReceiptItem.raw_text).where(ReceiptItem.product_id == p.id).distinct().limit(8)).all()
    return (f'product_id={p.id} "{p.name}" in {paths.get(p.category_id, "ohne Kategorie")} · {purchases} Käufe'
            f' · Bon-Texte: {"; ".join(texts) or "keine"}')


# ---------------------------------------------------------------- tools
class ToolError(ValueError):
    pass


class Turn:
    """State of one request: proposals so far and the categories they would create."""

    def __init__(self, db: Session, context: dict):
        self.db, self.context = db, context
        self.proposals: list[dict] = []
        self.planned: dict[str, dict] = {}   # planned id -> {name, parent_id}

    # helpers
    def path(self, cid: str) -> str:
        if cid in self.planned:
            p = self.planned[cid]
            return f"{self.path(p['parent_id'])} › {p['name']}"
        paths = taxonomy.paths(self.db)
        if cid not in paths:
            raise ToolError(f'Kategorie {cid} gibt es nicht')
        return paths[cid]

    def leaf(self, cid: str) -> str:
        if cid in self.planned:
            if any(p['parent_id'] == cid for p in self.planned.values()):
                raise ToolError(f'{cid} bekommt Unterkategorien und ist dann kein Blatt mehr')
            return self.path(cid)
        path = self.path(cid)
        if cid not in taxonomy.leaves(self.db) or any(p['parent_id'] == cid for p in self.planned.values()):
            raise ToolError(f'{cid} ({path}) ist kein Blatt: Produkte nur in Kategorien ohne Unterkategorie')
        return path

    # read
    def search_catalog(self, query: str):
        q = f'%{query.strip()}%'
        if len(query.strip()) < 2:
            raise ToolError('Suchbegriff zu kurz')
        paths = taxonomy.paths(self.db)
        cats = self.db.scalars(select(Category).where(Category.active.is_(True), or_(
            Category.name.ilike(q), cast(Category.synonyms, String).ilike(q))).limit(15)).all()
        prods = self.db.scalars(select(Product).where(or_(
            Product.name.ilike(q), Product.id.in_(select(ProductAlias.product_id).where(ProductAlias.raw_norm.ilike(normalize(q))))
        )).limit(20)).all()
        return {'categories': [{'id': c.id, 'path': paths.get(c.id)} for c in cats],
                'products': [{'id': p.id, 'name': p.name, 'category': paths.get(p.category_id)} for p in prods]}

    def list_category(self, category_id: str):
        path = self.path(category_id)
        if category_id in self.planned:
            return {'path': path, 'children': [], 'products': [], 'note': 'vorgeschlagen, noch leer'}
        children = self.db.scalars(select(Category).where(Category.parent_id == category_id, Category.active.is_(True))
                                   .order_by(Category.name)).all()
        products = self.db.scalars(select(Product).where(Product.category_id == category_id).order_by(Product.name)).all()
        return {'path': path, 'children': [{'id': c.id, 'name': c.name} for c in children]
                + [{'id': k, 'name': v['name'], 'vorgeschlagen': True} for k, v in self.planned.items() if v['parent_id'] == category_id],
                'products': [{'id': p.id, 'name': p.name} for p in products[:100]]}

    def product_details(self, product_id: int):
        p = self.db.get(Product, product_id)
        if p is None:
            raise ToolError(f'Produkt {product_id} gibt es nicht')
        aliases = self.db.scalars(select(ProductAlias.raw_norm).where(ProductAlias.product_id == p.id).limit(10)).all()
        stats = self.db.execute(select(func.count(ReceiptItem.id), func.min(ReceiptItem.paid_total), func.max(ReceiptItem.paid_total))
                                .where(ReceiptItem.product_id == p.id)).one()
        stores = self.db.scalars(select(func.coalesce(Market.name, Store.name)).select_from(Store).outerjoin(Market)
                                 .join(Receipt, Receipt.store_id == Store.id).join(ReceiptItem)
                                 .where(ReceiptItem.product_id == p.id).distinct().limit(5)).all()
        return {'id': p.id, 'name': p.name, 'category': taxonomy.paths(self.db).get(p.category_id), 'purchases': stats[0],
                'price_range': [str(stats[1]), str(stats[2])] if stats[0] else None, 'bon_texts': aliases, 'stores': stores}

    # proposals (checked, never applied here)
    def _propose(self, action: dict, label: str):
        self.proposals.append({**action, 'label': label})
        return {'ok': True, 'vorschlag': label}

    def propose_create_category(self, parent_id: str, name: str, synonyms: list[str]):
        try:
            name = taxonomy.clean_name(name)
        except ValueError as e:
            raise ToolError(str(e)) from None
        parent_path, warning = self.path(parent_id), None
        if parent_id not in self.planned:
            if (same := taxonomy.sibling(self.db, parent_id, name)):
                raise ToolError(f'gibt es schon: {same.id}')
            if self.db.scalar(select(func.count()).select_from(Product).where(Product.category_id == parent_id)):
                warning = (f'{parent_path} enthält Produkte und wird zur Gruppe: schlage für jedes davon '
                           'propose_edit_product in ein Blatt vor, sonst scheitert das Übernehmen')
        planned = f'{parent_id}.{taxonomy.slug(name)}'
        while planned in self.planned or self.db.get(Category, planned) is not None:
            planned += '_n'
        self.planned[planned] = {'name': name, 'parent_id': parent_id}
        self._propose({'type': 'create_category', 'id': planned, 'parent_id': parent_id, 'name': name,
                       'synonyms': [s for s in synonyms if s.strip()][:10]}, f'Neue Kategorie „{name}“ in {parent_path}')
        return {'ok': True, 'id': planned, **({'hinweis': warning} if warning else {})}

    def propose_assign_item(self, item_id: int, product_name: str, category_id: str):
        if item_id != self.context.get('item_id') or _item(self.db, item_id) is None:
            raise ToolError('nur die Bon-Zeile aus dem Kontext kann zugeordnet werden')
        name = ' '.join(product_name.split())
        if not name or len(name) > 120:
            raise ToolError('Produktname leer oder zu lang')
        path = self.leaf(category_id)
        existing = self.db.scalar(select(Product).where(func.lower(Product.name) == name.lower()))
        what = f'bestehendes Produkt „{existing.name}“' if existing else f'neues Produkt „{name}“'
        current = _item(self.db, item_id).product
        check = REVIEW_NOTE if current and big_change(current.name, name) else ''
        return self._propose({'type': 'assign_item', 'item_id': item_id, 'product_name': name, 'category_id': category_id},
                             f'Nur diese Zeile → {what} in {path}{check}')

    def propose_edit_product(self, product_id: int, name: str | None, category_id: str | None):
        p = self.db.get(Product, product_id)
        if p is None:
            raise ToolError(f'Produkt {product_id} gibt es nicht')
        name = ' '.join(name.split()) if name else None
        if not name and not category_id:
            raise ToolError('nichts zu ändern')
        parts = []
        if name and name != p.name:
            other = self.db.scalar(select(Product).where(func.lower(Product.name) == name.lower(), Product.id != p.id))
            parts.append(f'mit „{other.name}“ zusammenführen' if other else f'umbenennen in „{name}“')
        if category_id:
            parts.append(f'verschieben nach {self.leaf(category_id)}')
        if not parts:
            raise ToolError('nichts zu ändern: Name und Kategorie sind schon so')
        n = self.db.scalar(select(func.count(ReceiptItem.id)).where(ReceiptItem.product_id == p.id))
        return self._propose({'type': 'edit_product', 'product_id': product_id, 'name': name, 'category_id': category_id},
                             f'Produkt „{p.name}“ {" und ".join(parts)} (alle {n} Käufe)'
                             + (REVIEW_NOTE if name and big_change(p.name, name) else ''))

    def propose_rename_category(self, category_id: str, name: str):
        c = self.db.get(Category, category_id)
        if c is None or not c.active:
            raise ToolError(f'Kategorie {category_id} gibt es nicht')
        if c.source == 'yaml':
            raise ToolError('Kategorien aus dem Grundkatalog werden in categories.yaml umbenannt, nicht hier')
        try:
            name = taxonomy.clean_name(name)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return self._propose({'type': 'rename_category', 'category_id': category_id, 'name': name},
                             f'Kategorie „{c.name}“ → „{name}“')

    def call(self, name: str, args: dict):
        if name not in {t['name'] for t in TOOLS}:
            raise ToolError(f'unbekanntes Werkzeug {name}')
        return getattr(self, name)(**args)


# ---------------------------------------------------------------- loop
def _text(output: list) -> str:
    return '\n'.join(c['text'] for o in output if o.get('type') == 'message'
                     for c in o.get('content', []) if c.get('type') == 'output_text').strip()


def chat(db: Session, settings, messages: list[dict], context: dict) -> dict:
    s = Turn(db, context)
    instructions = f'{INSTRUCTIONS}\n\nKategorienbaum (id: Pfad):\n{catalog_text(db)}\n\n{context_text(db, context)}'
    items = [{'role': m['role'], 'content': m['content']} for m in messages]
    usage = {'input_tokens': 0, 'output_tokens': 0, 'rounds': 0, 'tools': []}
    for _ in range(MAX_ROUNDS):
        res = llm.respond(settings, instructions=instructions, input=items, tools=TOOLS)
        usage['rounds'] += 1
        for k in ('input_tokens', 'output_tokens'):
            usage[k] += (res.get('usage') or {}).get(k, 0)
        output = res.get('output') or []
        calls = [o for o in output if o.get('type') == 'function_call']
        if not calls:
            return {'reply': _text(output), 'proposals': s.proposals, 'usage': usage}
        items += output
        for c in calls:
            try:
                result = s.call(c['name'], json.loads(c.get('arguments') or '{}'))
            except (ToolError, TypeError, json.JSONDecodeError) as e:
                result = {'error': str(e)}
            usage['tools'].append(c['name'])
            items.append({'type': 'function_call_output', 'call_id': c['call_id'],
                          'output': json.dumps(result, ensure_ascii=False, default=str)})
    return {'reply': 'Ich bin hier nicht weitergekommen. Magst du es genauer beschreiben?', 'proposals': s.proposals,
            'usage': usage}


def apply(db: Session, actions: list[dict], user: dict | None) -> list[str]:
    """Run confirmed proposals in order as one change; planned category ids map to the real ones."""
    real: dict[str, str] = {}
    done = []

    def m(cid: str) -> str:
        return real.get(cid, cid)
    for a in actions:
        kind = a.get('type')
        if kind == 'create_category':
            c = taxonomy.create_category(db, m(a['parent_id']), a['name'], a.get('synonyms') or [], 'assistant', user)
            real[a['id']] = c.id
        elif kind == 'assign_item':
            item = _item(db, a['item_id'])
            if item is None:
                raise ValueError(f"receipt line {a['item_id']} not found")
            services.assign_product(db, item, a['product_name'], m(a['category_id']))
        elif kind == 'edit_product':
            p = db.get(Product, a['product_id'])
            if p is None:
                raise ValueError(f"product {a['product_id']} not found")
            cid = m(a['category_id']) if a.get('category_id') else None
            if cid:
                taxonomy.active(db, cid)
            services.edit_product(db, p, a.get('name'), cid)
        elif kind == 'rename_category':
            taxonomy.edit_category(db, taxonomy.active(db, a['category_id']), a['name'])
        else:
            raise ValueError(f'unknown action {kind}')
        done.append(a.get('label') or kind)
    db.flush()
    taxonomy.check_leaves(db)
    return done


# ---------------------------------------------------------------- routes
def _messages(messages: list[dict]) -> list[dict]:
    out = [{'role': m.get('role'), 'content': str(m.get('content') or '')[:MAX_TEXT]} for m in messages[-MAX_MESSAGES:]]
    if not out or any(m['role'] not in ('user', 'assistant') for m in out) or out[-1]['role'] != 'user':
        raise HTTPException(400, 'messages must alternate user/assistant and end with a user message')
    return out


@router.post('')
def ask(messages: list[dict] = Body(...), context: dict = Body({}), db: Session = Depends(get_db)):
    context = {k: context.get(k) for k in ('item_id', 'product_id', 'category_id') if context.get(k) is not None}
    return chat(db, get_settings(), _messages(messages), context)


@router.post('/apply')
def apply_route(actions: list[dict] = Body(..., embed=True), remember_item_id: int | None = Body(None),
                db: Session = Depends(get_db), user=Depends(require_user)):
    """`remember_item_id`: afterwards, don't ask again about this line's text at its store."""
    try:
        done = apply(db, actions, user)
        if remember_item_id is not None:
            item = _item(db, remember_item_id)
            if item is None:
                raise ValueError(f'receipt line {remember_item_id} not found')
            services.remember_line(db, item)
    except (ValueError, KeyError) as e:
        db.rollback()
        raise HTTPException(400, f'nicht übernommen: {e}')
    db.commit()
    return {'applied': done}
