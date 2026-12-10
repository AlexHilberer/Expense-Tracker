"""Data model (SYSTEM_SKETCH.md 9). Money as NUMERIC, raw extraction artefacts as JSONB."""
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, Time,
                        UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(12, 2)


class Market(Base):
    """One per chain (Netto, Lidl): what stats group by and the UI shows; app/markets.py."""
    __tablename__ = 'markets'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Store(Base):
    """One branch as printed (name + address)."""
    __tablename__ = 'stores'
    id: Mapped[int] = mapped_column(primary_key=True)
    chain: Mapped[str | None] = mapped_column(String(80), index=True)   # profile key, e.g. 'netto'; None = unknown
    name: Mapped[str] = mapped_column(String(200))                       # as printed
    address: Mapped[str | None] = mapped_column(Text)
    market_id: Mapped[int | None] = mapped_column(ForeignKey('markets.id', ondelete='SET NULL'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    market: Mapped[Market | None] = relationship()
    __table_args__ = (UniqueConstraint('name', 'address', name='uq_store_name_address'),)


class Upload(Base):
    """One user action: 1..n files (photos / PDF pages) of ONE receipt. A photo may still contain several
    receipts side by side -> several receipts per upload (segment)."""
    __tablename__ = 'uploads'
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default='queued')   # queued|processing|done|failed|duplicate_file
    error: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[str] = mapped_column(String(20), default='queued')    # queued|ocr|reading|checking|matching|done
    added_by_sub: Mapped[str | None] = mapped_column(String(200))
    added_by_name: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    documents: Mapped[list['Document']] = relationship(back_populates='upload', order_by='Document.position',
                                                       cascade='all, delete-orphan')
    receipts: Mapped[list['Receipt']] = relationship(back_populates='upload', order_by='Receipt.segment')


class Document(Base):
    __tablename__ = 'documents'
    id: Mapped[int] = mapped_column(primary_key=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey('uploads.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    filename: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(100))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(Text)            # relative to STORAGE_PATH
    upload: Mapped[Upload] = relationship(back_populates='documents')


class Receipt(Base):
    __tablename__ = 'receipts'
    id: Mapped[int] = mapped_column(primary_key=True)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey('uploads.id', ondelete='CASCADE'), index=True)
    segment: Mapped[int] = mapped_column(Integer, default=0)
    # done | needs_review | duplicate (confirmed duplicate, excluded from stats)
    status: Mapped[str] = mapped_column(String(20), default='done', index=True)
    review_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    validation: Mapped[dict | None] = mapped_column(JSONB)               # latest checks (after corrections too)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)       # confirmed/corrected by the user
    added_by_sub: Mapped[str | None] = mapped_column(String(200))
    added_by_name: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(20), default='photo')      # photo|pdf|manual
    store_id: Mapped[int | None] = mapped_column(ForeignKey('stores.id'), index=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, index=True)
    purchase_time: Mapped[time | None] = mapped_column(Time)
    date_source: Mapped[str | None] = mapped_column(String(20))           # printed|user|fallback (upload date)
    total: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default='EUR')
    payment_methods: Mapped[list] = mapped_column(JSONB, default=list)
    card_last4: Mapped[str | None] = mapped_column(String(4))
    vat: Mapped[list] = mapped_column(JSONB, default=list)
    tse_till_serial: Mapped[str | None] = mapped_column(String(100))
    tse_transaction: Mapped[str | None] = mapped_column(String(50))
    tse_signature_counter: Mapped[str | None] = mapped_column(String(50))
    printed_savings: Mapped[Decimal | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(Text)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey('receipts.id', ondelete='SET NULL'))
    duplicate_level: Mapped[str | None] = mapped_column(String(20))       # file|tse|fuzzy
    duplicate_resolution: Mapped[str | None] = mapped_column(String(20))  # same_purchase|bought_twice
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    upload: Mapped[Upload | None] = relationship(back_populates='receipts')
    store: Mapped[Store | None] = relationship()
    items: Mapped[list['ReceiptItem']] = relationship(back_populates='receipt', order_by='ReceiptItem.position',
                                                      cascade='all, delete-orphan')
    adjustments: Mapped[list['ReceiptAdjustment']] = relationship(back_populates='receipt',
                                                                  cascade='all, delete-orphan')
    __table_args__ = (Index('ix_receipt_tse', 'tse_till_serial', 'tse_transaction'),)


class ReceiptItem(Base):
    __tablename__ = 'receipt_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey('receipts.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(20))       # product|deposit|deposit_return|fee|other
    raw_text: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(10))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    line_total: Mapped[Decimal | None] = mapped_column(Money)       # printed, before discounts
    paid_total: Mapped[Decimal | None] = mapped_column(Money)       # after the item's applied discounts
    vat_code: Mapped[str | None] = mapped_column(String(5))
    store_section: Mapped[str | None] = mapped_column(String(100))
    source_rows: Mapped[list] = mapped_column(JSONB, default=list)
    # quantities (app/quantities.py): packs x content per pack = amount in kg | l | pcs
    count: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pack_size: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pack_unit: Mapped[str | None] = mapped_column(String(5))
    pack_source: Mapped[str | None] = mapped_column(String(20))       # text|llm|user
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    amount_unit: Mapped[str | None] = mapped_column(String(5))
    unit_price_normalized: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    product_id: Mapped[int | None] = mapped_column(ForeignKey('products.id', ondelete='SET NULL'), index=True)
    match_source: Mapped[str | None] = mapped_column(String(20))    # alias|alias_check|llm|user
    match_confidence: Mapped[float | None] = mapped_column(Float)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)

    receipt: Mapped[Receipt] = relationship(back_populates='items')
    product: Mapped['Product | None'] = relationship()
    discounts: Mapped[list['ItemDiscount']] = relationship(back_populates='item', cascade='all, delete-orphan')


class ItemDiscount(Base):
    __tablename__ = 'item_discounts'
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey('receipt_items.id', ondelete='CASCADE'), index=True)
    raw_text: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Money)
    percent: Mapped[float | None] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(30))
    already_included: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default='printed')   # printed|inferred
    source_rows: Mapped[list] = mapped_column(JSONB, default=list)
    item: Mapped[ReceiptItem] = relationship(back_populates='discounts')


class ReceiptAdjustment(Base):
    """Receipt-level coupon/discount that names no clearly identifiable article."""
    __tablename__ = 'receipt_adjustments'
    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey('receipts.id', ondelete='CASCADE'), index=True)
    raw_text: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Money)
    kind: Mapped[str] = mapped_column(String(30))
    reduces_vat_base: Mapped[bool | None] = mapped_column(Boolean)
    vat_code: Mapped[str | None] = mapped_column(String(5))
    candidate_article: Mapped[str | None] = mapped_column(Text)
    source_rows: Mapped[list] = mapped_column(JSONB, default=list)
    receipt: Mapped[Receipt] = relationship(back_populates='adjustments')


class ExtractionRun(Base):
    """Everything the debug view shows; also the source of learned examples (rows + verified result)."""
    __tablename__ = 'extraction_runs'
    id: Mapped[int] = mapped_column(primary_key=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey('uploads.id', ondelete='CASCADE'), index=True)
    receipt_id: Mapped[int | None] = mapped_column(ForeignKey('receipts.id', ondelete='SET NULL'), index=True)
    segment: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str] = mapped_column(String(20))
    rows: Mapped[list | None] = mapped_column(JSONB)
    pages: Mapped[list] = mapped_column(JSONB, default=list)
    instructions: Mapped[str | None] = mapped_column(Text)
    trace: Mapped[dict] = mapped_column(JSONB, default=dict)
    usage: Mapped[dict] = mapped_column(JSONB, default=dict)
    result: Mapped[dict] = mapped_column(JSONB)
    validation: Mapped[dict] = mapped_column(JSONB)
    second_opinion: Mapped[dict | None] = mapped_column(JSONB)
    seconds: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OcrCache(Base):
    """DocInt results by content hash: reprocessing never spends F0 quota twice."""
    __tablename__ = 'ocr_cache'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(50))
    result: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Category(Base):
    __tablename__ = 'categories'
    id: Mapped[str] = mapped_column(String(120), primary_key=True)   # stable slug from taxonomy YAML
    name: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('categories.id'), index=True)
    synonyms: Mapped[list] = mapped_column(JSONB, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)      # False = removed from YAML (history kept)
    source: Mapped[str] = mapped_column(String(20), default='yaml', server_default='yaml')   # yaml|user|llm|assistant
    confirmed: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')  # False = LLM-made, not yet seen
    created_by_name: Mapped[str | None] = mapped_column(String(200))


class Product(Base):
    """Generic product ('Milch 1,5%'), not brand-specific."""
    __tablename__ = 'products'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    category_id: Mapped[str | None] = mapped_column(ForeignKey('categories.id'), index=True)
    base_unit: Mapped[str | None] = mapped_column(String(10))   # kg|l|pcs
    source: Mapped[str] = mapped_column(String(20), default='llm')
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    category: Mapped[Category | None] = relationship()


class ProductAlias(Base):
    """raw article text (normalized) -> product. Store-specific first, then global (chain NULL)."""
    __tablename__ = 'product_aliases'
    id: Mapped[int] = mapped_column(primary_key=True)
    raw_norm: Mapped[str] = mapped_column(String(300))
    chain: Mapped[str] = mapped_column(String(80), default='')     # '' = any store
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id', ondelete='CASCADE'), index=True)
    source: Mapped[str] = mapped_column(String(20))                # llm|user
    confidence: Mapped[float] = mapped_column(Float)
    pack_size: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))   # remembered with the text
    pack_unit: Mapped[str | None] = mapped_column(String(5))
    pack_source: Mapped[str | None] = mapped_column(String(20))       # text|llm|user
    always_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default='false')  # learned from a big rename
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    product: Mapped[Product] = relationship()
    __table_args__ = (UniqueConstraint('raw_norm', 'chain', name='uq_alias_raw_chain'),)


class Job(Base):
    __tablename__ = 'jobs'
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))                 # extract|match
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default='queued', index=True)   # queued|running|done|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
