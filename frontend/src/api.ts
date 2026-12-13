// Typed client for the FastAPI backend (/api).
export type Store = { id: number; name: string; chain: string | null; address: string | null; market: string | null; market_id: number | null }
export type Market = { id: number; name: string; receipts: number; total: number; stores: { id: number; name: string; address: string | null }[] }
/** The market (chain) a receipt counts under; the printed name only when it has none. */
/** Copy of the set with `id` added or removed. */
export function toggleIn<T>(set: Set<T>, id: T) {
  const n = new Set(set)
  if (n.has(id)) n.delete(id); else n.add(id)
  return n
}
/** Direct children of a category (null = top level), sorted by name. */
export const childrenOf = (categories: Category[], parent: string | null) =>
  categories.filter(c => c.parent_id === parent).sort((a, b) => a.name.localeCompare(b.name, 'de'))
export const storeName = (s: Store | null | undefined, fallback = 'Unbekannter Markt') => s ? s.market ?? s.name : fallback
export type Reason = { kind: 'check' | 'duplicate' | 'products'; check?: string; detail?: string; level?: string; receipt_id?: number; count?: number; candidates?: number[] }
export type Check = { check: string; status: 'pass' | 'fail' | 'skip'; detail: string; lines?: number[]; rows?: string[] }
export type Validation = { ok: boolean; checks: Check[]; uncovered_rows?: string[] }
export type Row = { id: string; text: string; doc?: number; page?: number; segment?: number; polygons: number[][] }
export type Page = { document_index: number; page: number; width: number; height: number; unit: string; angle?: number }
export type Doc = { id: number; position: number; filename: string; mime: string; size: number; url: string; page_urls: string[] }
export type Discount = { id?: number; raw_text: string; amount: number; percent: number | null; kind: string; already_included: boolean; source_rows: string[] }
export type Item = {
  id: number; position: number; type: string; raw_text: string; quantity: number | null; unit: string | null
  unit_price: number | null; line_total: number | null; paid_total: number | null; vat_code: string | null
  store_section: string | null; source_rows: string[]; needs_review: boolean; match_source: string | null; remember_store: string | null
  match_confidence: number | null; discounts: Discount[]
  count: number | null; pack_size: number | null; pack_unit: string | null; pack_source: string | null
  amount: number | null; amount_unit: string | null; unit_price_normalized: number | null
  product: { id: number; name: string; category_id: string | null; category_path: string | null } | null
}
export type Adjustment = { id: number; raw_text: string; amount: number; kind: string; reduces_vat_base: boolean | null; vat_code: string | null; candidate_article: string | null; source_rows: string[] }
export type ReceiptSummary = {
  id: number; upload_id: number | null; segment: number; status: string; verified: boolean; source: string
  store: Store | null; date: string | null; time: string | null; total: number | null; currency: string
  date_source: 'printed' | 'user' | 'fallback' | null; upload_date: string | null
  items: number; review_reasons: Reason[]; items_to_review: number; created_at: string; thumb: string | null
  category_total?: number | null
  added_by: AddedBy | null; matching: boolean
}
export type AddedBy = { sub: string | null; name: string | null }
export type ReceiptJson = Record<string, any> & { lines: any[]; receipt_adjustments: any[] }
export type Receipt = Omit<ReceiptSummary, 'items'> & {
  payment_methods: { method: string; amount: number | null }[]; card_last4: string | null
  vat: { code: string; rate: number | null; gross: number | null; net: number | null; tax: number | null }[]
  tse: { till_serial: string | null; transaction_number: string | null; signature_counter: string | null }
  printed_savings: number | null; notes: string | null; validation: Validation | null
  duplicate_of: ReceiptSummary | null; duplicate_level: string | null; duplicate_resolution: string | null
  duplicate_candidates: ReceiptSummary[]
  items: Item[]; adjustments: Adjustment[]; documents: Doc[]; rows: Row[] | null; pages: Page[]
  has_second_opinion: boolean; json: ReceiptJson
}
export type Run = {
  id: number; created_at: string; method: string; rows: Row[] | null; pages: Page[]; instructions: string
  trace: { chain: string | null; detected_by: string | null; profile_version: number | null; examples: number[]; matching?: any; market?: { how: string; market: string | null } }
  usage: Record<string, any>; result: ReceiptJson; validation: Validation
  second_opinion: { method: string; receipt?: ReceiptJson; validation?: Validation; usage?: any; seconds?: number; error?: string } | null
  seconds: number
}
export type Debug = { receipt_id: number; upload_id: number | null; status: string; verified: boolean; validation: Validation | null; review_reasons: Reason[]; documents: Doc[]; current: ReceiptJson; runs: Run[] }
export type Stage = 'queued' | 'ocr' | 'reading' | 'checking' | 'matching' | 'done'
export type Upload = { id: number; status: string; stage: Stage; queue_position: number | null; error: string | null; created_at: string; added_by: AddedBy | null; documents: Doc[]; receipts: ReceiptSummary[] }
export type ActiveUploads = { running: Upload[]; recent: { done: number; review: number; failed: number }; finished: Upload[] }
export type AssistantContext = { item_id?: number; product_id?: number; category_id?: string }
export type Proposal = { type: 'create_category' | 'assign_item' | 'edit_product' | 'rename_category'; label: string } & Record<string, unknown>
export type AssistantReply = { reply: string; proposals: Proposal[]; usage: { rounds: number; tools: string[]; steps?: string[] } }
/** Pseudo categories of the stats endpoints (lines without a real category). */
export const SPECIAL_KEYS: [string, string][] = [['_deposit', 'Pfand (Saldo)'], ['_unmatched', 'Noch nicht zugeordnet']]
export type Category = { id: string; name: string; parent_id: string | null; path: string; synonyms: string[]; is_leaf: boolean; source: 'yaml' | 'user' | 'llm' | 'assistant'; confirmed: boolean }
export type ProductRow = { id: number; name: string; category_id: string | null; category_path: string | null; base_unit: string | null; confirmed: boolean; purchases: number; last_bought: string | null; spent: number }
export type ProductDetail = {
  id: number; name: string; category_id: string | null; category_path: string | null; base_unit: string | null
  history: { item_id: number; receipt_id: number; raw_text: string; date: string | null; store: Store | null; count: number | null; pack_size: number | null; amount: number | null; amount_unit: string | null; list_price: number | null; paid_price: number | null; unit_price_normalized: number | null; discounts: { kind: string; amount: number; raw_text: string }[] }[]
  totals: { unit: string; amount: number; spent: number; purchases: number; avg_price: number | null }[]
}
export type Overview = {
  receipts: number; total: number; to_review: number
  by_month: { month: string; total: number }[]; by_store: { store: string; market_id: number | null; total: number }[]
  discounts: { items: number; saved: number; by_kind: { kind: string; count: number; amount: number }[] }
}
export type Insights = {
  basket: { receipts: number; avg_total: number | null; avg_items: number | null; per_week: number; biggest: { id: number; date: string | null; store: string; total: number } | null }
  weekdays: { weekday: number; total: number; receipts: number }[]
  store_compare: { product_id: number; name: string; unit: string; cheapest: string; saving: number; stores: { store: string; avg: number; purchases: number }[] }[]
  new_products: { count: number; top: { product_id: number; name: string; first_bought: string; spent: number }[] }
}
export type PricePoint = { normal: number; paid: number; purchases: number }
export type Prices = { unit: string | null; series: (PricePoint & { bucket: string })[]; stores: (PricePoint & { store: string })[]; products: number; skipped: number }
export type Range = { date_from?: string; date_to?: string }
export type TsRow = { bucket: string; key: string; name: string; total: number }
export type TopProduct = { product_id: number; name: string; total: number; items: number; amount: number | null; amount_unit: string | null }
export type CatStat = { id: string; name: string; total: number; items: number; has_children: boolean }
export type Review = { receipts: ReceiptSummary[]; uploads: Upload[] }

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) { init.body = JSON.stringify(body); init.headers = { 'Content-Type': 'application/json' } }
  const res = await fetch(url, init)
  if (!res.ok) throw new Error(`${res.status} ${(await res.text()).slice(0, 300)}`)
  return res.json()
}

const qs = (p: Record<string, string | number | (string | number)[] | undefined | null>) => {
  const s = new URLSearchParams()
  Object.entries(p).forEach(([k, v]) => Array.isArray(v) ? v.forEach(x => s.append(k, String(x)))
    : v !== undefined && v !== null && v !== '' && s.set(k, String(v)))
  const t = s.toString()
  return t ? `?${t}` : ''
}

export type Me = { enabled: boolean; user: { sub: string; name: string | null; email: string | null } | null }

async function me(): Promise<Me | null> {
  const res = await fetch('/api/auth/me')
  if (res.status === 401) return null
  if (!res.ok) throw new Error(`${res.status}`)
  return res.json()
}

export const api = {
  me,
  logout: () => req<{ ok: boolean }>('POST', '/auth/logout'),
  uploads: () => req<Upload[]>('GET', '/api/uploads'),
  activeUploads: () => req<ActiveUploads>('GET', '/api/uploads/active'),
  upload: (files: File[]) => { const f = new FormData(); files.forEach(x => f.append('files', x, x.name)); return req<Upload>('POST', '/api/uploads', f) },
  reprocess: (id: number) => req<Upload>('POST', `/api/uploads/${id}/reprocess`),
  deleteUpload: (id: number) => req('DELETE', `/api/uploads/${id}`),
  receipts: (p: { status?: string; q?: string; added_by?: string; market_id?: string; category_id?: string; limit?: number } & Range = {}) => req<ReceiptSummary[]>('GET', `/api/receipts${qs(p)}`),
  receipt: (id: number) => req<Receipt>('GET', `/api/receipts/${id}`),
  debug: (id: number) => req<Debug>('GET', `/api/receipts/${id}/debug`),
  correct: (id: number, data: ReceiptJson) => req<Receipt>('PUT', `/api/receipts/${id}`, data),
  validateDraft: (id: number, data: ReceiptJson) => req<Validation>('POST', `/api/receipts/${id}/validate`, data),
  useSecondOpinion: (id: number) => req<Receipt>('POST', `/api/receipts/${id}/use-second-opinion`),
  duplicate: (id: number, resolution: 'same_purchase' | 'bought_twice', candidate?: number) => req<Receipt>('POST', `/api/receipts/${id}/duplicate`, { resolution, candidate }),
  setDate: (id: number, date: string | null) => req<Receipt>('POST', `/api/receipts/${id}/date`, { date }),
  setPack: (itemId: number, size: number | null, unit: string | null) => req<Receipt>('PUT', `/api/items/${itemId}/pack`, { size, unit }),
  deleteReceipt: (id: number) => req('DELETE', `/api/receipts/${id}`),
  manual: (data: ReceiptJson) => req<Receipt>('POST', '/api/receipts', data),
  setProduct: (itemId: number, product_name: string, category_id: string | null, remember = false) =>
    req('PUT', `/api/items/${itemId}/product`, { product_name, category_id, remember }),
  rememberItem: (itemId: number) => req('POST', `/api/items/${itemId}/remember`),
  review: () => req<Review>('GET', '/api/review'),
  categories: () => req<Category[]>('GET', '/api/categories'),
  products: (q?: string, limit?: number, category_id?: string) => req<ProductRow[]>('GET', `/api/products${qs({ q, limit, category_id })}`),
  product: (id: number) => req<ProductDetail>('GET', `/api/products/${id}`),
  assistant: (messages: { role: string; content: string }[], context: AssistantContext) =>
    req<AssistantReply>('POST', '/api/assistant', { messages, context }),
  assistantApply: (actions: Proposal[], remember_item_id?: number) =>
    req<{ applied: string[] }>('POST', '/api/assistant/apply', { actions, remember_item_id }),
  createCategory: (parent_id: string, name: string) => req<Category>('POST', '/api/categories', { parent_id, name }),
  editCategory: (id: string, body: { name?: string; confirmed?: boolean }) => req<Category>('PUT', `/api/categories/${encodeURIComponent(id)}`, body),
  deleteCategory: (id: string) => req<{ deleted: string }>('DELETE', `/api/categories/${encodeURIComponent(id)}`),
  createProduct: (name: string, category_id: string) => req<{ id: number; name: string; category_id: string }>('POST', '/api/products', { name, category_id }),
  deleteProduct: (id: number) => req<{ deleted: number }>('DELETE', `/api/products/${id}`),
  editProduct: (id: number, body: { name?: string; category_id?: string }) =>
    req<{ id: number; name: string; category_id: string | null; merged: boolean }>('PUT', `/api/products/${id}`, body),
  overview: (p: { date_from?: string; date_to?: string } = {}) => req<Overview>('GET', `/api/stats/overview${qs(p)}`),
  catStats: (p: { parent?: string; date_from?: string; date_to?: string }) => req<CatStat[]>('GET', `/api/stats/categories${qs(p)}`),
  catItems: (p: { category_id?: string; limit?: number } & Range) => req<TopProduct[]>('GET', `/api/stats/category-items${qs(p)}`),
  markets: () => req<Market[]>('GET', '/api/markets'),
  renameMarket: (id: number, name: string) => req<{ id: number; name: string; merged: boolean }>('PUT', `/api/markets/${id}`, { name }),
  deleteMarket: (id: number) => req<{ deleted: number }>('DELETE', `/api/markets/${id}`),
  setStoreMarket: (storeId: number, body: { market_id: number } | { name: string }) => req<{ id: number; name: string }>('PUT', `/api/stores/${storeId}/market`, body),
  insights: (p: Range) => req<Insights>('GET', `/api/stats/insights${qs(p)}`),
  prices: (p: { category_id?: string; product_ids?: number[]; granularity: 'week' | 'month' } & Range) => req<Prices>('GET', `/api/stats/prices${qs(p)}`),
  timeseries: (p: { granularity?: 'day' | 'week' | 'month'; by?: 'none' | 'category' | 'store'; categories?: string[] } & Range) => req<TsRow[]>('GET', `/api/stats/timeseries${qs(p)}`),
}

export const eur = (v: number | null | undefined, cur = 'EUR') =>
  v === null || v === undefined ? '–' : v.toLocaleString('de-DE', { style: 'currency', currency: cur || 'EUR' })

export const UNIT_LABEL: Record<string, string> = { kg: 'kg', l: 'l', pcs: 'Stk' }
/** 0.25 kg -> '250 g', 1.5 l -> '1,5 l', 6 pcs -> '6 Stk' */
export function fmtAmount(v: number | null | undefined, unit: string | null | undefined) {
  if (v === null || v === undefined || !unit) return ''
  if (unit === 'kg' && v < 1) return `${+(v * 1000).toFixed(0)} g`
  if (unit === 'l' && v < 1) return `${+(v * 1000).toFixed(0)} ml`
  return `${v.toLocaleString('de-DE', { maximumFractionDigits: 3 })} ${UNIT_LABEL[unit] ?? unit}`
}
export const perUnit = (unit: string | null | undefined) => `€/${UNIT_LABEL[unit ?? 'pcs'] ?? unit}`
export const eur0 = (v: number | null | undefined) =>
  v === null || v === undefined ? '–' : v.toLocaleString('de-DE', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
/** Upload timestamp as '03.11., 18:42'. */
export const fmtDateTime = (s: string) => new Date(s).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
export const fmtDate = (s: string | null | undefined) => s ? new Date(s + 'T00:00').toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }) : '–'
