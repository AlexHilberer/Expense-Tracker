"""REST API under /api; every route needs a login once OIDC is configured (auth.require_user)."""
import subprocess
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .auth import require_user
from . import services, stats, taxonomy
from .extraction import images, pdf, validate
from .config import get_settings
from .db import get_db
from .models import Category, Document, ExtractionRun, Job, Product, Receipt, ReceiptItem, Store, Upload
from .services import num
from .storage import LocalStorage

THUMB_WIDTH = 240
IMMUTABLE = {'Cache-Control': 'private, max-age=31536000, immutable'}  # files are content-addressed
router = APIRouter(prefix='/api', dependencies=[Depends(require_user)])
public = APIRouter(prefix='/api')


def storage() -> LocalStorage:
    return LocalStorage(get_settings().resolved_storage())


def _get(db: Session, model, id_):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, f'{model.__name__} {id_} not found')
    return obj


# ---------------------------------------------------------------- serializers
def store_json(s: Store | None):
    """`market`: the chain name the UI shows; `name`: as printed."""
    return s and {'id': s.id, 'name': s.name, 'chain': s.chain, 'address': s.address,
                  'market': s.market.name if s.market else None, 'market_id': s.market_id}


def added_by_json(x: Upload | Receipt):
    return {'sub': x.added_by_sub, 'name': x.added_by_name} if x.added_by_sub or x.added_by_name else None


def receipt_summary(r: Receipt):
    return {'id': r.id, 'upload_id': r.upload_id, 'segment': r.segment, 'status': r.status, 'verified': r.verified,
            'source': r.source, 'store': store_json(r.store),
            'date': r.purchase_date and r.purchase_date.isoformat(),
            'time': r.purchase_time and r.purchase_time.strftime('%H:%M'), 'date_source': r.date_source,
            'upload_date': r.upload.created_at.date().isoformat() if r.upload else None, 'total': num(r.total),
            'currency': r.currency, 'items': len(r.items), 'review_reasons': r.review_reasons or [],
            'items_to_review': sum(1 for i in r.items if i.needs_review), 'created_at': r.created_at.isoformat(),
            'added_by': added_by_json(r), 'matching': bool(r.upload and r.upload.stage == 'matching'),
            'thumb': next((f'/api/documents/{d.id}/thumb' for d in (r.upload.documents if r.upload else [])), None)}


def item_json(i: ReceiptItem, cat_paths: dict):
    p = i.product
    return {'id': i.id, 'position': i.position, 'type': i.type, 'raw_text': i.raw_text, 'quantity': num(i.quantity),
            'unit': i.unit, 'unit_price': num(i.unit_price), 'line_total': num(i.line_total),
            'paid_total': num(i.paid_total), 'vat_code': i.vat_code, 'store_section': i.store_section,
            'source_rows': i.source_rows or [], 'needs_review': i.needs_review,
            'count': num(i.count), 'pack_size': num(i.pack_size), 'pack_unit': i.pack_unit, 'pack_source': i.pack_source,
            'amount': num(i.amount), 'amount_unit': i.amount_unit, 'unit_price_normalized': num(i.unit_price_normalized),
            'match_source': i.match_source, 'match_confidence': i.match_confidence,
            'remember_store': stats.store_label(i.receipt.store) if i.receipt.store and i.receipt.store.chain else None,
            'product': p and {'id': p.id, 'name': p.name, 'category_id': p.category_id,
                              'category_path': cat_paths.get(p.category_id)},
            'discounts': [{'id': d.id, 'raw_text': d.raw_text, 'amount': num(d.amount), 'percent': d.percent,
                           'kind': d.kind, 'already_included': d.already_included, 'source_rows': d.source_rows or []}
                          for d in i.discounts]}


def documents_json(db: Session, upload_id: int | None):
    if not upload_id:
        return []
    return [{'id': d.id, 'position': d.position, 'filename': d.filename, 'mime': d.mime, 'size': d.size,
             'url': f'/api/documents/{d.id}/file',
             'page_urls': [f'/api/documents/{d.id}/page/{n}' for n in range(1, len(pdf_pages(d)) + 1)]
                          if d.mime == 'application/pdf' else []}
            for d in db.scalars(select(Document).where(Document.upload_id == upload_id).order_by(Document.position))]


def pdf_pages(d: Document) -> list:
    try:
        return pdf.render_pages(storage().path(d.path), storage().root / 'pages', str(d.id))
    except (OSError, subprocess.CalledProcessError):   # unreadable PDF: the original stays downloadable
        return []


# ---------------------------------------------------------------- uploads & documents
@public.get('/health')
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    queued = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(['queued', 'running'])))
    return {'ok': True, 'jobs_pending': queued}


@router.post('/uploads')
async def upload(files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                 user: dict | None = Depends(require_user)):
    """1..n files = photos/pages of ONE receipt (in order)."""
    data = [(f.filename or 'upload', await f.read(), f.content_type) for f in files]
    try:
        up = services.create_upload(db, storage(), data, user)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return upload_json(db, up)


def upload_json(db: Session, up: Upload):
    ahead = db.scalar(select(func.count()).select_from(Upload).where(Upload.stage == 'queued', Upload.id < up.id)) \
        if up.stage == 'queued' else 0
    return {'id': up.id, 'status': up.status, 'stage': up.stage, 'queue_position': ahead + 1 if up.stage == 'queued' else None,
            'error': up.error, 'created_at': up.created_at.isoformat(), 'added_by': added_by_json(up),
            'documents': documents_json(db, up.id),
            'receipts': [receipt_summary(r) for r in db.scalars(select(Receipt).where(Receipt.upload_id == up.id)
                                                                 .order_by(Receipt.segment))]}


@router.get('/uploads/active')
def active_uploads(db: Session = Depends(get_db)):
    """What the start page shows: uploads still in progress plus a summary of the last 24 h."""
    running = db.scalars(select(Upload).where(Upload.stage != 'done').order_by(Upload.id)).all()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    finished = db.scalars(select(Upload).where(Upload.stage == 'done', Upload.created_at >= since)
                          .order_by(Upload.id.desc())).all()
    review = sum(1 for u in finished if any(r.status == 'needs_review' for r in u.receipts))
    failed = sum(1 for u in finished if u.status == 'failed')
    return {'running': [upload_json(db, u) for u in running],
            'recent': {'done': len(finished) - review - failed, 'review': review, 'failed': failed},
            'finished': [upload_json(db, u) for u in finished[:5]]}


@router.get('/uploads')
def list_uploads(limit: int = 50, db: Session = Depends(get_db)):
    return [upload_json(db, u) for u in db.scalars(select(Upload).order_by(Upload.id.desc()).limit(limit))]


@router.get('/uploads/{upload_id}')
def get_upload(upload_id: int, db: Session = Depends(get_db)):
    return upload_json(db, _get(db, Upload, upload_id))


@router.post('/uploads/{upload_id}/reprocess')
def reprocess(upload_id: int, db: Session = Depends(get_db)):
    up = _get(db, Upload, upload_id)
    up.status, up.error, up.stage = 'queued', None, 'queued'
    services.enqueue(db, 'extract', upload_id=up.id)
    db.commit()
    return upload_json(db, up)


@router.delete('/uploads/{upload_id}')
def delete_upload(upload_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, Upload, upload_id))
    db.commit()
    return {'deleted': upload_id}


@router.get('/documents/{doc_id}/file')
def document_file(doc_id: int, db: Session = Depends(get_db)):
    d = _get(db, Document, doc_id)
    return FileResponse(storage().path(d.path), media_type=d.mime, filename=d.filename, headers=IMMUTABLE,
                        content_disposition_type='inline')


@router.get('/documents/{doc_id}/page/{number}')
def document_page(doc_id: int, number: int, db: Session = Depends(get_db)):
    pages = pdf_pages(_get(db, Document, doc_id))
    if not 1 <= number <= len(pages):
        raise HTTPException(404, f'no page {number}')
    return FileResponse(pages[number - 1], media_type='image/png', headers=IMMUTABLE)


@router.get('/documents/{doc_id}/thumb')
def document_thumb(doc_id: int, db: Session = Depends(get_db)):
    d = _get(db, Document, doc_id)
    source = storage().path(d.path) if d.mime.startswith('image/') else next(iter(pdf_pages(d)), None)
    if source is None:
        raise HTTPException(404, 'no thumbnail for this file')
    cached = storage().root / 'thumbs' / f'{d.id}.jpg'
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        im = images.upright(images.open_image(source))
        im.thumbnail((THUMB_WIDTH, THUMB_WIDTH * 3))
        im.convert('RGB').save(cached, 'JPEG', quality=75)
    return FileResponse(cached, media_type='image/jpeg', headers=IMMUTABLE)


# ---------------------------------------------------------------- receipts
@router.get('/receipts')
def list_receipts(status: str | None = None, store_id: int | None = None, q: str | None = None,
                  date_from: date | None = None, date_to: date | None = None, added_by: str | None = None,
                  market_id: int | None = None, category_id: str | None = None,
                  limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    """`market_id`/`category_id` drill down from the stats, so they count like the stats do."""
    stmt = select(Receipt).options(selectinload(Receipt.items).selectinload(ReceiptItem.product),
                                   selectinload(Receipt.store), selectinload(Receipt.upload).selectinload(Upload.documents))
    in_category = taxonomy.in_subtree(Product.category_id, category_id) if category_id else None
    if market_id or category_id:
        stmt = stats.counted(stmt, None, None)
    if market_id:
        stmt = stmt.where(Receipt.store.has(Store.market_id == market_id))
    if category_id:
        stmt = stmt.where(Receipt.items.any(ReceiptItem.product.has(in_category)))
    if status:
        stmt = stmt.where(Receipt.status == status)
    if store_id:
        stmt = stmt.where(Receipt.store_id == store_id)
    if added_by:
        stmt = stmt.where(Receipt.added_by_sub == added_by)
    if date_from:
        stmt = stmt.where(Receipt.purchase_date >= date_from)
    if date_to:
        stmt = stmt.where(Receipt.purchase_date <= date_to)
    if q:
        stmt = stmt.where(Receipt.items.any(ReceiptItem.raw_text.ilike(f'%{q}%')))
    stmt = stmt.order_by(Receipt.purchase_date.desc().nulls_first(), Receipt.purchase_time.desc().nulls_last(),
                         Receipt.id.desc()).limit(limit).offset(offset)
    if not category_id:
        return [receipt_summary(r) for r in db.scalars(stmt)]
    inside = lambda i: i.product and (i.product.category_id == category_id
                                      or (i.product.category_id or '').startswith(category_id + '.'))
    return [{**receipt_summary(r), 'category_total': num(sum((i.paid_total or 0) for i in r.items if inside(i)))}
            for r in db.scalars(stmt)]


@router.get('/receipts/{receipt_id}')
def get_receipt(receipt_id: int, db: Session = Depends(get_db)):
    r = _get(db, Receipt, receipt_id)
    cat_paths = taxonomy.paths(db)
    dup = db.get(Receipt, r.duplicate_of_id) if r.duplicate_of_id else None
    run = services.latest_run(db, r.id)
    return {**receipt_summary(r), 'payment_methods': r.payment_methods, 'card_last4': r.card_last4, 'vat': r.vat,
            'tse': {'till_serial': r.tse_till_serial, 'transaction_number': r.tse_transaction,
                    'signature_counter': r.tse_signature_counter},
            'printed_savings': num(r.printed_savings), 'notes': r.notes, 'validation': r.validation,
            'duplicate_of': dup and receipt_summary(dup), 'duplicate_level': r.duplicate_level,
            'duplicate_candidates': [receipt_summary(c) for c in db.scalars(select(Receipt).where(Receipt.id.in_(
                [c for x in r.review_reasons if x['kind'] == 'duplicate' for c in x.get('candidates') or [x['receipt_id']]])))],
            'duplicate_resolution': r.duplicate_resolution,
            'items': [item_json(i, cat_paths) for i in r.items],
            'adjustments': [{'id': a.id, 'raw_text': a.raw_text, 'amount': num(a.amount), 'kind': a.kind,
                             'reduces_vat_base': a.reduces_vat_base, 'vat_code': a.vat_code,
                             'candidate_article': a.candidate_article, 'source_rows': a.source_rows or []}
                            for a in r.adjustments],
            'documents': documents_json(db, r.upload_id),
            'rows': run.rows if run else None, 'pages': run.pages if run else [],
            'has_second_opinion': bool(run and run.second_opinion and run.second_opinion.get('receipt')),
            'json': services.receipt_to_json(r)}


@router.get('/receipts/{receipt_id}/debug')
def debug(receipt_id: int, db: Session = Depends(get_db)):
    r = _get(db, Receipt, receipt_id)
    runs = db.scalars(select(ExtractionRun).where(ExtractionRun.receipt_id == r.id)
                      .order_by(ExtractionRun.id.desc())).all()
    current = services.receipt_to_json(r)
    return {'receipt_id': r.id, 'upload_id': r.upload_id, 'segment': r.segment, 'status': r.status,
            'verified': r.verified, 'validation': r.validation, 'review_reasons': r.review_reasons,
            'documents': documents_json(db, r.upload_id), 'current': current,
            'runs': [{'id': x.id, 'created_at': x.created_at.isoformat(), 'method': x.method, 'rows': x.rows,
                      'pages': x.pages, 'instructions': x.instructions, 'trace': x.trace, 'usage': x.usage,
                      'result': x.result, 'validation': x.validation, 'second_opinion': x.second_opinion,
                      'seconds': x.seconds} for x in runs]}


@router.put('/receipts/{receipt_id}')
def correct_receipt(receipt_id: int, data: dict = Body(...), db: Session = Depends(get_db)):
    r = _get(db, Receipt, receipt_id)
    services.correct(db, r, data)
    return get_receipt(receipt_id, db)


@router.post('/receipts/{receipt_id}/validate')
def validate_draft(receipt_id: int, data: dict = Body(...), db: Session = Depends(get_db)):
    """Checks for an unsaved draft (live highlighting while editing); changes nothing."""
    run = services.latest_run(db, _get(db, Receipt, receipt_id).id)
    return validate.run(data, run.rows if run else None)


@router.post('/receipts/{receipt_id}/confirm')
def confirm_receipt(receipt_id: int, db: Session = Depends(get_db)):
    services.confirm(db, _get(db, Receipt, receipt_id))
    return get_receipt(receipt_id, db)


@router.post('/receipts/{receipt_id}/use-second-opinion')
def use_second_opinion(receipt_id: int, db: Session = Depends(get_db)):
    r = _get(db, Receipt, receipt_id)
    run = services.latest_run(db, r.id)
    if not (run and run.second_opinion and run.second_opinion.get('receipt')):
        raise HTTPException(400, 'no second opinion available')
    services.apply_json(db, r, run.second_opinion['receipt'], (run.trace or {}).get('chain'))
    services.refresh_review(db, r, None)
    services.enqueue(db, 'match', receipt_id=r.id)
    db.commit()
    return get_receipt(receipt_id, db)


@router.post('/receipts/{receipt_id}/duplicate')
def duplicate(receipt_id: int, resolution: str = Body(..., embed=True), candidate: int | None = Body(None, embed=True),
              db: Session = Depends(get_db)):
    try:
        services.resolve_duplicate(db, _get(db, Receipt, receipt_id), resolution, candidate)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return get_receipt(receipt_id, db)


@router.post('/receipts/{receipt_id}/date')
def set_date(receipt_id: int, date_: date | None = Body(None, alias='date', embed=True), db: Session = Depends(get_db)):
    """Missing date on the receipt: the user enters it, or sends null to use the upload date."""
    services.set_date(db, _get(db, Receipt, receipt_id), date_)
    return get_receipt(receipt_id, db)


@router.put('/items/{item_id}/pack')
def set_item_pack(item_id: int, size: Decimal | None = Body(None), unit: str | None = Body(None),
                  db: Session = Depends(get_db)):
    """Content of one pack, e.g. {size: 500, unit: 'g'}; null size removes it."""
    item = _get(db, ReceiptItem, item_id)
    try:
        services.set_pack(db, item, size, unit)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return get_receipt(item.receipt_id, db)


@router.post('/receipts')
def manual_receipt(data: dict = Body(...), db: Session = Depends(get_db), user: dict | None = Depends(require_user)):
    try:
        r = services.create_manual(db, data, user)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e)) from None
    return get_receipt(r.id, db)


@router.delete('/receipts/{receipt_id}')
def delete_receipt(receipt_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, Receipt, receipt_id))
    db.commit()
    return {'deleted': receipt_id}


@router.put('/items/{item_id}/product')
def set_item_product(item_id: int, product_name: str = Body(...), category_id: str | None = Body(None),
                     remember: bool = Body(False), db: Session = Depends(get_db)):
    """`remember`: a big rename is not asked again at this store (other stores keep asking)."""
    item = _get(db, ReceiptItem, item_id)
    if category_id and category_id not in taxonomy.leaves(db):
        raise HTTPException(400, f'{category_id} is not a leaf category')
    p = services.assign_product(db, item, product_name, category_id)
    if remember:
        _remember(db, item)
    db.commit()
    return {'product_id': p.id, 'name': p.name, 'category_id': p.category_id}


@router.post('/items/{item_id}/remember')
def remember_item(item_id: int, db: Session = Depends(get_db)):
    _remember(db, _get(db, ReceiptItem, item_id))
    db.commit()
    return {'remembered': item_id}


def _remember(db: Session, item: ReceiptItem):
    try:
        services.remember_line(db, item)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- review inbox
@router.get('/review')
def review(db: Session = Depends(get_db)):
    """One queue: every receipt with an open point (checks, unsure products, date, duplicate) + failed uploads."""
    receipts = db.scalars(select(Receipt).where(Receipt.status == 'needs_review').order_by(Receipt.id)).all()
    failed = db.scalars(select(Upload).where(Upload.status.in_(['failed', 'duplicate_file']))
                        .order_by(Upload.id.desc()).limit(50)).all()
    return {'receipts': [receipt_summary(r) for r in receipts],
            'uploads': [upload_json(db, u) for u in failed]}


# ---------------------------------------------------------------- taxonomy & products
@router.get('/categories')
def categories(db: Session = Depends(get_db)):
    paths = taxonomy.paths(db)
    leaves = taxonomy.leaves(db)
    return [category_json(c, paths, leaves)
            for c in db.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.id))]


def category_json(c: Category, paths: dict, leaves: dict):
    return {'id': c.id, 'name': c.name, 'parent_id': c.parent_id, 'path': paths.get(c.id), 'synonyms': c.synonyms,
            'is_leaf': c.id in leaves, 'source': c.source, 'confirmed': c.confirmed}


def _category_change(db: Session, change):
    """Run a catalog change, keep products in leaves, answer 400 with the reason otherwise."""
    try:
        result = change()
        taxonomy.check_leaves(db)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    db.commit()
    return result


@router.post('/categories')
def create_category(parent_id: str = Body(...), name: str = Body(...), synonyms: list[str] = Body([]),
                    db: Session = Depends(get_db)):
    """A new subcategory; under a leaf that already holds products this fails until they are moved."""
    c = _category_change(db, lambda: taxonomy.create_category(db, parent_id, name, synonyms, 'user'))
    return category_json(c, taxonomy.paths(db), taxonomy.leaves(db))


@router.put('/categories/{category_id}')
def edit_category(category_id: str, name: str | None = Body(None), confirmed: bool | None = Body(None),
                  db: Session = Depends(get_db)):
    c = _get(db, Category, category_id)
    _category_change(db, lambda: taxonomy.edit_category(db, c, name, confirmed))
    return category_json(c, taxonomy.paths(db), taxonomy.leaves(db))


@router.delete('/categories/{category_id}')
def delete_category(category_id: str, db: Session = Depends(get_db)):
    c = _get(db, Category, category_id)
    _category_change(db, lambda: taxonomy.delete_category(db, c))
    return {'deleted': category_id}


@router.post('/products')
def create_product(name: str = Body(...), category_id: str = Body(...), db: Session = Depends(get_db)):
    if not name.strip():
        raise HTTPException(400, 'product name must not be empty')
    if category_id not in taxonomy.leaves(db):
        raise HTTPException(400, f'{category_id} is not a leaf category')
    p = services.create_product(db, name, category_id)
    db.commit()
    return {'id': p.id, 'name': p.name, 'category_id': p.category_id}


@router.delete('/products/{product_id}')
def delete_product(product_id: int, db: Session = Depends(get_db)):
    try:
        services.delete_product(db, _get(db, Product, product_id))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {'deleted': product_id}


@router.put('/products/{product_id}')
def edit_product(product_id: int, name: str | None = Body(None), category_id: str | None = Body(None),
                 db: Session = Depends(get_db)):
    product = _get(db, Product, product_id)
    if name is not None and not name.strip():
        raise HTTPException(400, 'product name must not be empty')
    if category_id and category_id not in taxonomy.leaves(db):
        raise HTTPException(400, f'{category_id} is not a leaf category')
    p = services.edit_product(db, product, name, category_id)
    db.commit()
    return {'id': p.id, 'name': p.name, 'category_id': p.category_id, 'merged': p.id != product_id}


@router.get('/products')
def products(q: str | None = None, category_id: str | None = None, limit: int = 200, db: Session = Depends(get_db)):
    stmt = (select(Product, func.count(ReceiptItem.id), func.max(Receipt.purchase_date), func.sum(ReceiptItem.paid_total))
            .outerjoin(ReceiptItem, ReceiptItem.product_id == Product.id)
            .outerjoin(Receipt, Receipt.id == ReceiptItem.receipt_id)
            .group_by(Product.id).order_by(func.count(ReceiptItem.id).desc(), Product.name).limit(limit))
    if q:
        stmt = stmt.where(Product.name.ilike(f'%{q}%'))
    if category_id:
        stmt = stmt.where(taxonomy.in_subtree(Product.category_id, category_id))
    paths = taxonomy.paths(db)
    return [{'id': p.id, 'name': p.name, 'category_id': p.category_id, 'category_path': paths.get(p.category_id),
             'base_unit': p.base_unit, 'confirmed': p.confirmed, 'purchases': n,
             'last_bought': last and last.isoformat(), 'spent': round(float(spent or 0), 2)}
            for p, n, last, spent in db.execute(stmt)]


@router.get('/products/{product_id}')
def product_detail(product_id: int, db: Session = Depends(get_db)):
    """Price history: per purchase list price, paid price, unit price, store, discounts."""
    p = _get(db, Product, product_id)
    items = db.scalars(select(ReceiptItem).join(Receipt).where(ReceiptItem.product_id == p.id,
                                                               Receipt.status != 'duplicate')
                       .order_by(Receipt.purchase_date)).all()
    history = []
    for i in items:
        history.append({'item_id': i.id, 'receipt_id': i.receipt_id, 'raw_text': i.raw_text,
                        'date': i.receipt.purchase_date and i.receipt.purchase_date.isoformat(),
                        'store': store_json(i.receipt.store), 'count': num(i.count), 'pack_size': num(i.pack_size),
                        'amount': num(i.amount), 'amount_unit': i.amount_unit,
                        'list_price': num(i.line_total), 'paid_price': num(i.paid_total),
                        'unit_price_normalized': num(i.unit_price_normalized),
                        'discounts': [{'kind': d.kind, 'amount': num(d.amount), 'raw_text': d.raw_text}
                                      for d in i.discounts]})
    totals = defaultdict(lambda: {'amount': 0.0, 'spent': 0.0, 'purchases': 0})
    for h in history:
        t = totals[h['amount_unit'] or 'pcs']
        t['amount'] += h['amount'] or 0
        t['spent'] += h['paid_price'] or 0
        t['purchases'] += 1
    return {'id': p.id, 'name': p.name, 'category_id': p.category_id,
            'category_path': taxonomy.paths(db).get(p.category_id), 'base_unit': p.base_unit, 'history': history,
            'totals': [{'unit': u, 'amount': round(t['amount'], 3), 'spent': round(t['spent'], 2),
                        'purchases': t['purchases'], 'avg_price': round(t['spent'] / t['amount'], 2) if t['amount'] else None}
                       for u, t in totals.items()]}
