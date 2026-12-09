"""taxonomy/categories.yaml -> categories table. Stable ids; removed nodes become inactive; `replaces` merges."""
from pathlib import Path

import yaml
from sqlalchemy import select, update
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
        elif (c.name, c.parent_id, c.synonyms, c.active) != (n['name'], n['parent_id'], n['synonyms'], True):
            c.name, c.parent_id, c.synonyms, c.active = n['name'], n['parent_id'], n['synonyms'], True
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
        if cid not in ids and c.active:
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
    all_paths = paths(db)
    parents = {c.parent_id for c in db.scalars(select(Category).where(Category.active.is_(True)))}
    return {cid: p for cid, p in all_paths.items() if cid not in parents}
