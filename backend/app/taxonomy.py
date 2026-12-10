"""taxonomy/categories.yaml -> categories table (the base catalog) plus categories created in the app.

YAML nodes: stable ids, removed nodes become inactive, `replaces` merges. App nodes (source user|llm|assistant)
are never touched by the sync. Products live only in leaves (`check_leaves`).
"""
import re
import unicodedata
from pathlib import Path

import yaml
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .models import Category, Product


def load(path: Path) -> list[dict]:
    """Flatten the nested YAML into [{id, name, parent_id, synonyms, replaces}] (parents first)."""
    out, seen = [], set()

    def walk(nodes, parent):
        for n in nodes or []:
            if n['id'] in seen:
                raise ValueError(f'duplicate category id {n["id"]}')
            seen.add(n['id'])
            out.append({'id': n['id'], 'name': n['name'], 'parent_id': parent,
                        'synonyms': n.get('synonyms') or [], 'replaces': n.get('replaces') or []})
            walk(n.get('children'), n['id'])

    walk(yaml.safe_load(Path(path).read_text(encoding='utf-8')), None)
    return out


def sync(db: Session, path: Path) -> dict:
    nodes = load(path)
    existing = {c.id: c for c in db.scalars(select(Category))}
    created = updated = 0
    for n in nodes:
        c = existing.get(n['id'])
        if c is None:
            db.add(Category(id=n['id'], name=n['name'], parent_id=n['parent_id'], synonyms=n['synonyms'], active=True))
            created += 1
        elif (c.name, c.parent_id, c.synonyms, c.active, c.source) != (n['name'], n['parent_id'], n['synonyms'], True, 'yaml'):
            c.name, c.parent_id, c.synonyms, c.active = n['name'], n['parent_id'], n['synonyms'], True
            c.source, c.confirmed = 'yaml', True
            updated += 1
        db.flush()
    merged = 0
    for n in nodes:
        for old in n['replaces']:
            merged += db.execute(update(Product).where(Product.category_id == old)
                                 .values(category_id=n['id'])).rowcount
    ids = {n['id'] for n in nodes}
    deactivated = 0
    for cid, c in existing.items():
        if cid not in ids and c.active and c.source == 'yaml':
            c.active = False
            deactivated += 1
    db.commit()
    return {'nodes': len(nodes), 'created': created, 'updated': updated, 'deactivated': deactivated,
            'products_moved': merged}


def paths(db: Session) -> dict[str, str]:
    """id -> 'Lebensmittel › Molkereiprodukte › Milch' (for prompts and UI)."""
    cats = {c.id: c for c in db.scalars(select(Category))}

    def path(cid):
        parts = []
        while cid:
            c = cats[cid]
            parts.append(c.name)
            cid = c.parent_id
        return ' › '.join(reversed(parts))

    return {cid: path(cid) for cid, c in cats.items() if c.active}


def leaves(db: Session) -> dict[str, str]:
    """Only leaf categories take products, so every product sits at least two levels deep."""
    active = db.scalars(select(Category).where(Category.active.is_(True))).all()
    parents = {c.parent_id for c in active}
    nested = {c.id for c in active if c.parent_id is not None}
    return {cid: p for cid, p in paths(db).items() if cid in nested and cid not in parents}


# ---------------------------------------------------------------- categories created in the app
CATCH_ALL = {'sonstiges', 'sonstige', 'andere', 'anderes', 'diverses', 'divers', 'verschiedenes', 'allgemein', 'rest'}
MAX_NAME = 80


def slug(name: str) -> str:
    s = name.lower()
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        s = s.replace(a, b)
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '_', s).strip('_') or 'kategorie'


def squash(text: str | None) -> str:
    """Collapse runs of whitespace; names typed by users and models arrive with stray spaces."""
    return ' '.join((text or '').split())


def in_subtree(column, category_id: str):
    """SQL filter: the category itself or anything below it (ids are dotted paths)."""
    return or_(column == category_id, column.like(category_id + '.%'))


def clean_name(name: str) -> str:
    name = squash(name)
    if not name:
        raise ValueError('category name must not be empty')
    if len(name) > MAX_NAME:
        raise ValueError(f'category name longer than {MAX_NAME} characters: {name[:20]}...')
    if name.lower().strip('. ') in CATCH_ALL:
        raise ValueError(f'"{name}" is a catch-all - name the kind of product instead')
    return name


def active(db: Session, cid: str | None) -> Category:
    c = db.get(Category, cid) if cid else None
    if c is None or not c.active:
        raise ValueError(f'unknown category {cid}')
    return c


def sibling(db: Session, parent_id: str, name: str) -> Category | None:
    return db.scalar(select(Category).where(Category.parent_id == parent_id, Category.active.is_(True),
                                            func.lower(Category.name) == name.lower()))


def create_category(db: Session, parent_id: str, name: str, synonyms: list[str] | None = None,
                    source: str = 'user') -> Category:
    """New node under an active parent; a sibling with the same name is reused instead of duplicated."""
    parent, name = active(db, parent_id), clean_name(name)
    if (same := sibling(db, parent.id, name)):
        return same
    base = f'{parent.id}.{slug(name)}'
    cid, n = base, 2
    while db.get(Category, cid) is not None:
        cid, n = f'{base}_{n}', n + 1
    c = Category(id=cid, name=name, parent_id=parent.id, synonyms=[s.strip() for s in synonyms or [] if s.strip()],
                 active=True, source=source, confirmed=source != 'llm')
    db.add(c)
    db.flush()
    return c


def edit_category(db: Session, c: Category, name: str | None = None, confirmed: bool | None = None) -> Category:
    if name is not None:
        name = clean_name(name)
        if (same := sibling(db, c.parent_id, name)) and same.id != c.id:
            raise ValueError(f'"{name}" already exists here')
        c.name = name
    if confirmed or name is not None:
        c.confirmed = True
    db.flush()
    return c


def delete_category(db: Session, c: Category):
    """Only app-made nodes without children or products; YAML nodes are removed in the YAML."""
    if c.source == 'yaml':
        raise ValueError(f'{c.name} comes from the base catalog - remove it in categories.yaml')
    if db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == c.id, Category.active.is_(True))):
        raise ValueError(f'{c.name} still has subcategories')
    if db.scalar(select(func.count()).select_from(Product).where(Product.category_id == c.id)):
        raise ValueError(f'{c.name} still has products - move them first')
    db.delete(c)
    db.flush()


def check_leaves(db: Session):
    """Products only in leaves: checked on the final state, so 'new child + move the products' is one change."""
    parents = select(Category.parent_id).where(Category.active.is_(True), Category.parent_id.is_not(None))
    top = select(Category.id).where(Category.parent_id.is_(None))
    bad = db.scalars(select(Product).where(Product.category_id.in_(parents) | Product.category_id.in_(top))
                     .limit(3)).all()
    if bad:
        names = ', '.join(p.name for p in bad)
        raise ValueError(f'products must sit in a leaf below a top-level category, these would not: {names}')
