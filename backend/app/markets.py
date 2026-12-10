"""Markets: one per chain (Netto, Lidl…); every printed store/branch points to one. Stats group by market.
A new store joins the market of a sibling (same chain or same printed name), else its profile's `display_name`;
an unknown chain is filed by the LLM, which picks a known market or names a new one. Users rename and merge."""
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import taxonomy
from .auth import require_user
from .config import Settings, get_settings
from .db import get_db
from .extraction import knowledge, llm
from .models import Market, Receipt, Store
from .stats import counted

router = APIRouter(prefix='/api', dependencies=[Depends(require_user)])

INSTRUCTIONS = """You file a shop from a receipt under a market = the retail chain or brand (Netto, Lidl, REWE, dm).
Pick the known market it belongs to: printed variants, OCR errors, branch names, suffixes like 'Marken-Discount',
'Filiale', 'Center', 'GmbH' or a city all belong to the same chain. Only if no known market fits, give the clean
chain name for a new one (no branch, address, city or legal form) and set market_id to null."""

SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['market_id', 'new_name'],
          'properties': {'market_id': {'anyOf': [{'type': 'integer'}, {'type': 'null'}]},
                         'new_name': {'anyOf': [{'type': 'string'}, {'type': 'null'}]}}}


def _clean(name: str) -> str:
    return taxonomy.squash(name)[:taxonomy.MAX_NAME]


def by_name(db: Session, name: str) -> Market:
    """The market with this name (case ignored), created if missing."""
    name = _clean(name)
    if not name:
        raise ValueError('market name is empty')
    hit = db.scalar(select(Market).where(func.lower(Market.name) == name.lower()))
    if hit is None:
        hit = Market(name=name)
        db.add(hit)
        db.flush()
    return hit


def _display_name(chain: str) -> str | None:
    profiles = knowledge.load_profiles(get_settings().store_profiles_dir)
    return next((p.get('display_name') for p in profiles if p.get('chain') == chain), None)


def _ask(db: Session, settings: Settings, store: Store) -> tuple[Market, dict]:
    known = db.execute(select(Market.id, Market.name, func.array_agg(func.distinct(Store.name)))
                       .outerjoin(Store, Store.market_id == Market.id).group_by(Market.id).order_by(Market.name)).all()
    text = (f'Printed name: {store.name}\nAddress: {store.address or "unknown"}\n\nKnown markets:\n'
            + '\n'.join(f'{i}: {n} (printed as: {", ".join(x for x in printed if x)})' for i, n, printed in known))
    res, _ = llm.structured(settings, instructions=INSTRUCTIONS, name='market', schema=SCHEMA,
                            content=[{'type': 'input_text', 'text': text}])
    if res['market_id'] is not None and (hit := db.get(Market, res['market_id'])):
        return hit, {'how': 'llm', 'market': hit.name}
    name = _clean(res['new_name'] or '') or store.name
    return by_name(db, name), {'how': 'llm_new', 'market': name}


def assign(db: Session, store: Store | None, settings: Settings | None = None) -> dict | None:
    """File a store without a market; returns the decision for the debug trace (None: nothing to do).
    Without `settings` (user edits, backfill) no LLM is asked: an unknown chain gets a market named like the store."""
    if store is None or store.market_id is not None:
        return None
    same = [func.lower(Store.name) == store.name.lower()] + ([Store.chain == store.chain] if store.chain else [])
    sibling = db.scalar(select(Store).where(Store.id != store.id, Store.market_id.is_not(None), or_(*same))
                        .order_by(Store.id))
    if sibling is not None:
        market, decision = sibling.market, {'how': 'sibling', 'market': sibling.market.name}
    elif store.chain and (name := _display_name(store.chain)):
        market, decision = by_name(db, name), {'how': 'profile', 'market': name}
    elif settings is not None:
        market, decision = _ask(db, settings, store)
    else:
        market, decision = by_name(db, store.name), {'how': 'name', 'market': store.name}
    store.market = market
    db.flush()
    return decision


def backfill(db: Session) -> int:
    """Give every store from before the market table a market (no LLM)."""
    stores = db.scalars(select(Store).where(Store.market_id.is_(None)).order_by(Store.id)).all()
    for s in stores:
        assign(db, s)
    db.commit()
    return len(stores)


def market_json(m: Market) -> dict:
    return {'id': m.id, 'name': m.name}


@router.get('/markets')
def list_markets(db: Session = Depends(get_db)):
    """Every market with its printed store variants, receipts and spend (duplicates left out)."""
    spend = dict((mid, (n, t)) for mid, n, t in db.execute(counted(
        select(Store.market_id, func.count(Receipt.id), func.sum(Receipt.total)).select_from(Receipt).join(Store)
        .group_by(Store.market_id), None, None)))
    stores: dict[int, list] = {}
    for s in db.scalars(select(Store).order_by(Store.name, Store.address)):
        stores.setdefault(s.market_id, []).append({'id': s.id, 'name': s.name, 'address': s.address})
    return [{**market_json(m), 'receipts': spend.get(m.id, (0, 0))[0], 'total': round(float(spend.get(m.id, (0, 0))[1] or 0), 2),
             'stores': stores.get(m.id, [])}
            for m in db.scalars(select(Market).order_by(Market.name))]


@router.put('/markets/{market_id}')
def rename_market(market_id: int, name: str = Body(..., embed=True), db: Session = Depends(get_db)):
    """Rename; a name that already exists merges this market into that one."""
    m = db.get(Market, market_id) or _missing(market_id)
    name = _clean(name)
    if not name:
        raise HTTPException(400, 'name is empty')
    other = db.scalar(select(Market).where(func.lower(Market.name) == name.lower(), Market.id != m.id))
    if other is None:
        m.name = name
        db.commit()
        return {**market_json(m), 'merged': False}
    for s in db.scalars(select(Store).where(Store.market_id == m.id)):
        s.market_id = other.id
    db.delete(m)
    db.commit()
    return {**market_json(other), 'merged': True}


@router.delete('/markets/{market_id}')
def delete_market(market_id: int, db: Session = Depends(get_db)):
    m = db.get(Market, market_id) or _missing(market_id)
    if db.scalar(select(func.count()).select_from(Store).where(Store.market_id == m.id)):
        raise HTTPException(400, f'market {m.name!r} still has stores')
    db.delete(m)
    db.commit()
    return {'deleted': market_id}


@router.put('/stores/{store_id}/market')
def set_store_market(store_id: int, market_id: int | None = Body(None, embed=True), name: str | None = Body(None, embed=True),
                     db: Session = Depends(get_db)):
    """Move a printed store (all its receipts) to another market or a new one given by name."""
    s = db.get(Store, store_id)
    if s is None:
        raise HTTPException(404, f'store {store_id} not found')
    if market_id is not None:
        s.market = db.get(Market, market_id) or _missing(market_id)
    elif name and _clean(name):
        s.market = by_name(db, name)
    else:
        raise HTTPException(400, 'market_id or name is required')
    db.commit()
    return market_json(s.market)


def _missing(market_id: int):
    raise HTTPException(404, f'market {market_id} not found')
