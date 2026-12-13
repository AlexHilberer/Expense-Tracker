"""Use cases: upload -> extract -> persist -> dedup -> match; corrections (which become learned examples)."""
import mimetypes
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from . import dedup, markets, matching, quantities, stats, taxonomy
from .config import Settings
from .extraction import knowledge, pdf, pipeline, validate
from .models import (Category, Document, ExtractionRun, ItemDiscount, Job, Market, OcrCache, Product, ProductAlias, Receipt, ReceiptAdjustment,
                     ReceiptItem, Store, Upload)
from .storage import LocalStorage

ALLOWED = ('image/', 'application/pdf')


# ---------------------------------------------------------------- helpers
class DbOcrCache:
    def __init__(self, db: Session):
        self.db = db

    def get(self, key):
        hit = self.db.get(OcrCache, key)
        return hit.result if hit else None

    def put(self, key, model, result):
        self.db.merge(OcrCache(key=key, model=model, result=result))
        self.db.commit()


def _dec(v) -> Decimal | None:
    if v is None or v == '':
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _date(v) -> date | None:
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


def _time(v) -> time | None:
    if not v:
        return None
    try:
        return time.fromisoformat(v if len(v) > 5 else v + ':00')
    except ValueError:
        return None


def num(v) -> float | None:
    """Decimal from the database as a JSON number."""
    return float(v) if v is not None else None


def enqueue(db: Session, kind: str, **payload) -> Job:
    job = Job(kind=kind, payload=payload)
    db.add(job)
    db.flush()
    return job


# ---------------------------------------------------------------- upload
def added_by(user: dict | None) -> dict:
    return {'added_by_sub': user.get('sub'), 'added_by_name': user.get('name') or user.get('email')} if user else {}


def create_upload(db: Session, storage: LocalStorage, files: list[tuple[str, bytes, str | None]],
                  user: dict | None = None) -> Upload:
    """files: [(filename, bytes, content_type)] = photos/pages of ONE receipt, in order."""
    if not files:
        raise ValueError('no files')
    upload = Upload(status='queued', stage='queued', **added_by(user))
    db.add(upload)
    db.flush()
    shas = []
    for pos, (name, data, ctype) in enumerate(files):
        ctype = ctype or mimetypes.guess_type(name)[0] or 'application/octet-stream'
        if pdf.is_pdf(data):
            ctype = 'application/pdf'
        if not ctype.startswith(ALLOWED):
            raise ValueError(f'{name}: unsupported type {ctype}')
        rel, sha = storage.save(data, Path(name).suffix or mimetypes.guess_extension(ctype) or '')
        shas.append(sha)
        db.add(Document(upload_id=upload.id, position=pos, filename=name, mime=ctype, sha256=sha, size=len(data),
                        path=rel))
    db.flush()
    # duplicate level 1: exactly these files were uploaded before
    prev = db.scalars(select(Document.upload_id).where(Document.sha256.in_(shas), Document.upload_id != upload.id)
                      .group_by(Document.upload_id)).all()
    for up_id in prev:
        if set(db.scalars(select(Document.sha256).where(Document.upload_id == up_id))) == set(shas):
            upload.status, upload.stage = 'duplicate_file', 'done'
            upload.error = f'identical files already uploaded (upload #{up_id})'
            break
    if upload.status == 'queued':
        enqueue(db, 'extract', upload_id=upload.id)
    db.commit()
    return upload


# ---------------------------------------------------------------- receipt <-> JSON
def receipt_to_json(r: Receipt) -> dict:
    """Same shape as the extraction schema (used for corrections, examples, validation)."""
    return {
        'store_chain': r.store.name if r.store else None, 'store_address': r.store.address if r.store else None,
        'date': r.purchase_date.isoformat() if r.purchase_date else None,
        'time': r.purchase_time.strftime('%H:%M') if r.purchase_time else None,
        'currency': r.currency, 'total': num(r.total), 'payment_methods': r.payment_methods or [],
        'card_last4': r.card_last4, 'vat': r.vat or [],
        'tse': {'till_serial': r.tse_till_serial, 'transaction_number': r.tse_transaction,
                'signature_counter': r.tse_signature_counter, 'start': None},
        'printed_savings_summary': num(r.printed_savings), 'notes': r.notes or '',
        'lines': [{'raw_text': i.raw_text, 'type': i.type, 'quantity': num(i.quantity), 'unit': i.unit,
                   'unit_price': num(i.unit_price), 'line_total': num(i.line_total), 'vat_code': i.vat_code,
                   'store_section': i.store_section, 'source_rows': i.source_rows or [],
                   'discounts': [{'raw_text': d.raw_text, 'amount': num(d.amount), 'percent': d.percent, 'kind': d.kind,
                                  'already_included': d.already_included, 'source_rows': d.source_rows or []}
                                 for d in i.discounts]} for i in r.items],
        'receipt_adjustments': [{'raw_text': a.raw_text, 'amount': num(a.amount), 'kind': a.kind,
                                 'reduces_vat_base': a.reduces_vat_base, 'vat_code': a.vat_code,
                                 'candidate_article': a.candidate_article, 'source_rows': a.source_rows or []}
                                for a in r.adjustments],
    }


def store_for(db: Session, name: str | None, address: str | None, chain: str | None) -> Store | None:
    """The printed store (branch) for a name and address, created on first sight."""
    if not name and not chain:
        return None
    name = (name or chain).strip()
    q = select(Store).where(Store.address == address) if address else select(Store).where(Store.address.is_(None))
    hit = db.scalar(q.where(Store.chain == chain) if chain else q.where(Store.name == name))
    if hit is None:
        hit = db.scalar(q.where(Store.name == name))
    if hit is None:
        hit = Store(chain=chain, name=name, address=address)
        db.add(hit)
        db.flush()
    elif chain and not hit.chain:
        hit.chain = chain
    return hit


def apply_json(db: Session, r: Receipt, data: dict, chain: str | None, keep_matches: bool = True,
               date_source: str = 'user', settings: Settings | None = None) -> dict | None:
    """Write receipt JSON into the relational model (replaces items and adjustments).
    Returns how a new store was filed under a market (the LLM is only asked with `settings`)."""
    old_matches = {(i.raw_text, i.position): i for i in r.items} if keep_matches else {}
    old_date = r.purchase_date
    r.store = store_for(db, data.get('store_chain'), data.get('store_address'),
                     chain or (r.store.chain if r.store else None))
    market = markets.assign(db, r.store, settings)
    r.purchase_date, r.purchase_time = _date(data.get('date')), _time(data.get('time'))
    if r.purchase_date is None:
        r.date_source = None
    elif r.purchase_date != old_date or r.date_source is None:
        r.date_source = date_source
    r.total, r.currency = _dec(data.get('total')), (data.get('currency') or 'EUR')[:3]
    r.payment_methods, r.card_last4 = data.get('payment_methods') or [], data.get('card_last4')
    r.vat = data.get('vat') or []
    tse = data.get('tse') or {}
    r.tse_till_serial, r.tse_transaction = tse.get('till_serial'), tse.get('transaction_number')
    r.tse_signature_counter = tse.get('signature_counter')
    r.printed_savings, r.notes = _dec(data.get('printed_savings_summary')), data.get('notes') or None
    r.items.clear()
    r.adjustments.clear()
    db.flush()
    for pos, l in enumerate(data.get('lines') or []):
        discounts = [ItemDiscount(raw_text=d.get('raw_text') or '', amount=_dec(d.get('amount')) or Decimal(0),
                                  percent=d.get('percent'), kind=d.get('kind') or 'other',
                                  already_included=bool(d.get('already_included')),
                                  source_rows=d.get('source_rows') or []) for d in l.get('discounts') or []]
        total = _dec(l.get('line_total'))
        paid = None if total is None else total + sum((d.amount for d in discounts if not d.already_included),
                                                       Decimal(0))
        item = ReceiptItem(position=pos, type=l.get('type') or 'product', raw_text=l.get('raw_text') or '',
                           quantity=_dec(l.get('quantity')), unit=l.get('unit'), unit_price=_dec(l.get('unit_price')),
                           line_total=total, paid_total=paid, vat_code=l.get('vat_code'),
                           store_section=l.get('store_section'), source_rows=l.get('source_rows') or [],
                           discounts=discounts)
        if old := old_matches.get((item.raw_text, pos)):
            if old.product_id:
                item.product_id, item.match_source, item.match_confidence = (old.product_id, old.match_source,
                                                                             old.match_confidence)
                item.needs_review = old.needs_review
            if old.pack_source == 'user':
                item.pack_size, item.pack_unit, item.pack_source = old.pack_size, old.pack_unit, 'user'
        r.items.append(item)
    for a in data.get('receipt_adjustments') or []:
        r.adjustments.append(ReceiptAdjustment(
            raw_text=a.get('raw_text') or '', amount=_dec(a.get('amount')) or Decimal(0), kind=a.get('kind') or 'other',
            reduces_vat_base=a.get('reduces_vat_base'), vat_code=a.get('vat_code'),
            candidate_article=a.get('candidate_article'), source_rows=a.get('source_rows') or []))
    db.flush()
    return market


def latest_run(db: Session, receipt_id: int) -> ExtractionRun | None:
    return db.scalar(select(ExtractionRun).where(ExtractionRun.receipt_id == receipt_id)
                     .order_by(ExtractionRun.id.desc()))


def refresh_review(db: Session, r: Receipt, rows: list | None):
    """Re-run the checks and duplicate detection; derive status and reasons."""
    r.validation = validate.run(receipt_to_json(r), rows)
    reasons = []
    if not r.verified:
        # VAT only guards the extraction (second opinion); the user never has to look at it
        reasons += [{'kind': 'check', 'check': c['check'], 'detail': c['detail']}
                    for c in r.validation['checks'] if c['status'] == 'fail' and c['check'] != 'vat_per_rate']
        if r.purchase_date is None:   # cut-off photo: never guess, ask
            reasons.append({'kind': 'check', 'check': 'date_present', 'detail': 'no purchase date found - please add it'})
    unsure = sum(1 for i in r.items if i.needs_review)
    if unsure:
        reasons.append({'kind': 'products', 'count': unsure})
    dup, level = dedup.find(db, r)
    if dup and r.duplicate_resolution != 'bought_twice':
        r.duplicate_of_id, r.duplicate_level = dup.id, level
        reasons.append({'kind': 'duplicate', 'level': level, 'receipt_id': dup.id})
    elif not dup and r.duplicate_resolution != 'bought_twice' and (cands := dedup.nodate_candidates(db, r)):
        r.duplicate_of_id, r.duplicate_level = cands[0].id, 'nodate'
        reasons.append({'kind': 'duplicate', 'level': 'nodate', 'receipt_id': cands[0].id,
                        'candidates': [c.id for c in cands]})
    elif not dup:
        r.duplicate_of_id = r.duplicate_level = None
    r.review_reasons = reasons
    if r.status != 'duplicate':
        r.status = 'needs_review' if reasons else 'done'


def refresh_status(db: Session, r: Receipt):
    run = latest_run(db, r.id)
    refresh_review(db, r, run.rows if run else None)


# ---------------------------------------------------------------- learned examples
def examples_provider(db: Session, settings: Settings, exclude_upload: int | None):
    def examples_for(chain: str, text: str) -> list[dict]:
        if settings.examples_per_receipt <= 0:
            return []
        q = (select(Receipt).join(Store).where(Receipt.verified.is_(True), Store.chain == chain)
             .order_by(Receipt.updated_at.desc()).limit(30))
        if exclude_upload:
            q = q.where(Receipt.upload_id != exclude_upload)
        cands = []
        for r in db.scalars(q):
            run = latest_run(db, r.id)
            if run and run.rows:
                ex_text = '\n'.join(x['text'] for x in run.rows)
                cands.append((knowledge.similarity(text, ex_text),
                              {'receipt_id': r.id, 'rows': run.rows, 'receipt': receipt_to_json(r)}))
        cands.sort(key=lambda c: -c[0])
        return [c[1] for c in cands[:settings.examples_per_receipt]]
    return examples_for


# ---------------------------------------------------------------- processing
def process_upload(db: Session, settings: Settings, storage: LocalStorage, upload_id: int):
    upload = db.get(Upload, upload_id)
    upload.status, upload.error, upload.stage = 'processing', None, 'reading'
    db.commit()
    paths = [storage.path(d.path) for d in upload.documents]

    def on_stage(stage: str):
        upload.stage = stage
        db.commit()

    try:
        results = pipeline.run(settings, paths, profiles=knowledge.load_profiles(settings.store_profiles_dir),
                               ocr_cache=DbOcrCache(db), examples_for=examples_provider(db, settings, upload.id),
                               second_opinion=settings.second_opinion, on_stage=on_stage)
    except Exception as e:
        db.rollback()
        upload = db.get(Upload, upload_id)
        upload.status, upload.error, upload.stage = 'failed', f'{type(e).__name__}: {e}', 'done'
        db.commit()
        raise
    # reprocessing replaces previous results of this upload
    db.execute(delete(Receipt).where(Receipt.upload_id == upload.id))
    source = 'pdf' if all(d.mime == 'application/pdf' for d in upload.documents) else 'photo'
    for res in results:
        r = Receipt(upload_id=upload.id, segment=res.segment, source=source, added_by_sub=upload.added_by_sub,
                    added_by_name=upload.added_by_name)
        db.add(r)
        db.flush()
        market = apply_json(db, r, res.receipt, res.trace.get('chain'), keep_matches=False, date_source='printed',
                            settings=settings)
        db.add(ExtractionRun(upload_id=upload.id, receipt_id=r.id, segment=res.segment, method=res.method,
                             rows=res.rows, pages=res.pages, instructions=res.instructions,
                             trace={**res.trace, 'market': market or {'how': 'known', 'market': stats.store_label(r.store)}},
                             usage=res.usage, result=res.receipt, validation=res.validation,
                             second_opinion=res.second_opinion, seconds=res.seconds))
        refresh_review(db, r, res.rows)
        db.flush()
        enqueue(db, 'match', receipt_id=r.id)
    upload.status, upload.stage = 'done', 'matching' if results else 'done'
    db.commit()


def run_matching(db: Session, settings: Settings, receipt_id: int):
    r = db.get(Receipt, receipt_id)
    if r is None:
        return
    stats = matching.match_receipt(db, settings, r)
    run = latest_run(db, r.id)
    if run is not None:
        run.trace = {**(run.trace or {}), 'matching': stats}
    db.flush()
    refresh_review(db, r, run.rows if run else None)
    if r.upload and not pending_matches(db, r.upload, except_receipt=r.id):
        r.upload.stage = 'done'
    db.commit()


def pending_matches(db: Session, upload: Upload, except_receipt: int | None = None) -> int:
    ids = [x.id for x in upload.receipts if x.id != except_receipt]
    if not ids:
        return 0
    return db.scalar(select(func.count()).select_from(Job).where(
        Job.kind == 'match', Job.status.in_(['queued', 'running']),
        Job.payload['receipt_id'].as_integer().in_(ids)))


# ---------------------------------------------------------------- user actions
def correct(db: Session, r: Receipt, data: dict):
    """User-corrected receipt JSON -> verified -> becomes a learned example for its store."""
    apply_json(db, r, data, None)
    r.verified = True
    db.flush()
    confirm_products(db, r)
    refresh_status(db, r)
    db.commit()
    enqueue(db, 'match', receipt_id=r.id)
    db.commit()


def confirm(db: Session, r: Receipt):
    r.verified = True
    confirm_products(db, r)
    refresh_status(db, r)
    db.commit()


def confirm_products(db: Session, r: Receipt):
    """Confirming a receipt confirms the products shown on it (remembered like a manual assignment)."""
    chain = matching.chain_of(r)
    for item in r.items:
        if item.needs_review and item.product is not None:
            matching.set_alias(db, item.raw_text, chain, item.product, 'user', 1.0)
            item.match_source, item.match_confidence, item.needs_review = 'user', 1.0, False


def resolve_duplicate(db: Session, r: Receipt, resolution: str, receipt_id: int | None = None):
    if resolution == 'same_purchase':
        if receipt_id is not None:
            offered = {x.get('receipt_id') for x in r.review_reasons if x['kind'] == 'duplicate'} | {
                c for x in r.review_reasons if x['kind'] == 'duplicate' for c in x.get('candidates', [])}
            if receipt_id not in offered:
                raise ValueError(f'receipt {receipt_id} is not a duplicate candidate')
            r.duplicate_of_id = receipt_id
        r.status, r.duplicate_resolution = 'duplicate', 'same_purchase'
        r.review_reasons = [x for x in r.review_reasons if x['kind'] != 'duplicate']
    elif resolution == 'bought_twice':
        r.duplicate_resolution = 'bought_twice'
        r.review_reasons = [x for x in r.review_reasons if x['kind'] != 'duplicate']
        r.status = 'needs_review' if r.review_reasons else 'done'   # also undoes a confirmed duplicate
    else:
        raise ValueError('resolution must be same_purchase or bought_twice')
    db.commit()


def assign_product(db: Session, item: ReceiptItem, product_name: str, category_id: str | None):
    """User decision -> alias with confidence 1.0 (store-specific) -> deterministic next time."""
    product = matching.get_or_create_product(db, product_name, category_id, None, 'user')
    if category_id:
        product.category_id = category_id
        confirm_category(db, category_id)
    product.confirmed = True
    chain = matching.chain_of(item.receipt)
    alias = matching.set_alias(db, item.raw_text, chain, product, 'user', 1.0)
    if item.product is not None and matching.big_change(item.product.name, product.name):
        alias.always_review = True
    touched = {item.receipt}
    for other in db.scalars(select(ReceiptItem).where(ReceiptItem.raw_text == item.raw_text,
                                                      ReceiptItem.match_source.is_distinct_from('user'))):
        if other.id == item.id or (other.receipt.store and (other.receipt.store.chain or '') == chain):
            other.product, other.match_source, other.match_confidence = product, 'user', 1.0
            other.needs_review = False
            touched.add(other.receipt)
    db.flush()
    for r in touched:
        refresh_status(db, r)
    return product


def remember_line(db: Session, item: ReceiptItem):
    """'This is right, don't ask again' for one store: a chain alias without the review flag; other stores keep it."""
    store = item.receipt.store
    if not store or not store.chain:
        raise ValueError('remembering needs a known store chain')
    db.flush()
    product = db.get(Product, item.product_id) if item.product_id else None   # the relationship may lag a reassignment
    if product is None:
        raise ValueError(f'line {item.id} has no product to remember')
    matching.set_alias(db, item.raw_text, store.chain, product, 'user', 1.0).always_review = False
    item.match_source, item.match_confidence, item.needs_review = 'user', 1.0, False
    db.flush()
    refresh_status(db, item.receipt)


def edit_product(db: Session, product: Product, name: str | None, category_id: str | None) -> Product:
    """Rename / move a product; renaming to another product's name merges both (items and aliases move over).
    A big rename keeps its learned receipt texts under review on every later match."""
    target = product
    if name and name.strip() != product.name:
        other = db.scalar(select(Product).where(func.lower(Product.name) == name.strip().lower(), Product.id != product.id))
        flag = {'always_review': True} if matching.big_change(product.name, name) else {}
        if other:
            db.execute(update(ReceiptItem).where(ReceiptItem.product_id == product.id).values(product_id=other.id))
            db.execute(update(ProductAlias).where(ProductAlias.product_id == product.id).values(product_id=other.id, **flag))
            db.delete(product)
            target = other
        else:
            if flag:
                db.execute(update(ProductAlias).where(ProductAlias.product_id == product.id).values(**flag))
            product.name = name.strip()
    if category_id:
        target.category_id = category_id
        confirm_category(db, category_id)
    target.confirmed = True
    db.flush()
    return target


def create_product(db: Session, name: str, category_id: str) -> Product:
    """User-created product (also a place to file future purchases); an existing name is reused, not duplicated."""
    product = matching.get_or_create_product(db, name, category_id, None, 'user')
    product.category_id, product.confirmed = category_id, True
    confirm_category(db, category_id)
    db.flush()
    return product


def confirm_category(db: Session, category_id: str):
    """Filing a product into an LLM-made category is the user accepting it."""
    if (c := db.get(Category, category_id)) is not None:
        c.confirmed = True


def delete_product(db: Session, product: Product):
    """Only products without purchases can go; others are merged by renaming them to another product."""
    if db.scalar(select(func.count(ReceiptItem.id)).where(ReceiptItem.product_id == product.id)):
        raise ValueError(f'{product.name} has purchases - merge it into another product instead')
    db.delete(product)
    db.commit()


def set_date(db: Session, r: Receipt, value: date | None):
    """User enters the missing date; if they skip (None), the upload date is used."""
    if value is None:
        created = r.upload.created_at if r.upload else datetime.now()
        r.purchase_date, r.date_source = created.date(), 'fallback'
    else:
        r.purchase_date, r.date_source = value, 'user'
    refresh_status(db, r)
    db.commit()


def set_pack(db: Session, item: ReceiptItem, size: Decimal | None, unit: str | None):
    """User-corrected pack content, remembered for this article text at this store."""
    pack = quantities.to_base(size, unit) if size is not None else None
    if size is not None and pack is None:
        raise ValueError(f'unknown unit {unit!r} (use g, kg, ml, l, pcs)')
    item.pack_size, item.pack_unit = pack if pack else (None, None)
    item.pack_source = 'user' if pack else None   # None: fall back to the size printed in the text
    matching.apply_quantities(item, None, None)
    chain = matching.chain_of(item.receipt)
    alias = db.scalar(select(ProductAlias).where(ProductAlias.raw_norm == matching.normalize(item.raw_text),
                                                 ProductAlias.chain == chain))
    if alias:
        alias.pack_size, alias.pack_unit = pack if pack else (None, None)
        alias.pack_source = 'user' if pack else None
    db.commit()


def create_manual(db: Session, data: dict, user: dict | None = None) -> Receipt:
    """Lines with `product_id` or `category_id` are assigned like a user correction; the rest is matched later."""
    r = Receipt(source='manual', verified=True, **added_by(user))
    db.add(r)
    db.flush()
    apply_json(db, r, data, None)
    market_id = data.get('market_id')
    if market_id and r.store and db.get(Market, market_id) and not db.scalar(
            select(func.count()).select_from(Receipt).where(Receipt.store_id == r.store.id, Receipt.id != r.id)):
        r.store.market_id = market_id                   # a new store follows the market the user picked
    leaves = taxonomy.leaves(db)
    for item, line in zip(r.items, data.get('lines') or []):
        if line.get('product_id'):
            product = db.get(Product, line['product_id'])
            if product is None:
                raise ValueError(f"unknown product {line['product_id']}")
            assign_product(db, item, product.name, product.category_id)
        elif line.get('category_id'):
            if line['category_id'] not in leaves:
                raise ValueError(f"{line['category_id']} is not a leaf category")
            assign_product(db, item, item.raw_text, line['category_id'])
    refresh_review(db, r, None)
    enqueue(db, 'match', receipt_id=r.id)
    db.commit()
    return r
