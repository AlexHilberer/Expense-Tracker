// Manual receipt as a plain form: market, date, and per line a catalog product (or a new one with its category).
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { api, eur, type ReceiptJson } from '../api'
import { CategoryPicker } from '../components/CategoryPicker'
import { Hint } from '../components/Hint'
import { Icon } from '../components/Icon'
import { toastError } from '../components/Toast'
import { todayIso } from '../period'
import { NumCell } from './receipt/cells'

type Line = { name: string; category: string; quantity: number | null; price: number | null; deposit: boolean }
const NEW = 'new'
const newLine = (deposit = false): Line => ({ name: deposit ? 'Pfand' : '', category: '', quantity: 1, price: null, deposit })
const lineTotal = (l: Line) => (l.price === null ? null : Math.round((l.quantity ?? 1) * l.price * 100) / 100)

export function ManualEntry() {
  const nav = useNavigate()
  const markets = useQuery({ queryKey: ['markets'], queryFn: api.markets, staleTime: 30000 })
  const products = useQuery({ queryKey: ['products', ''], queryFn: () => api.products() })
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories })
  const [market, setMarket] = useState('')
  const [marketName, setMarketName] = useState('')
  const [date, setDate] = useState(todayIso())
  const [lines, setLines] = useState<Line[]>([newLine()])
  const [busy, setBusy] = useState(false)

  const known = (name: string) => products.data?.find(p => p.name.toLowerCase() === name.trim().toLowerCase())
  const set = (i: number, patch: Partial<Line>) => setLines(ls => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const filled = lines.filter(l => l.name.trim() && l.price !== null)
  const sum = filled.reduce((s, l) => s + (lineTotal(l) ?? 0), 0)
  const storeName = market === NEW ? marketName.trim() : markets.data?.find(m => String(m.id) === market)?.name ?? ''

  const save = async () => {
    setBusy(true)
    try {
      const data = {
        store_chain: storeName, store_address: null, date, time: null, currency: 'EUR', total: Math.round(sum * 100) / 100,
        payment_methods: [], card_last4: null, vat: [], tse: { till_serial: null, transaction_number: null, signature_counter: null, start: null },
        printed_savings_summary: null, notes: '', receipt_adjustments: [], market_id: market && market !== NEW ? Number(market) : undefined,
        lines: filled.map(l => ({
          raw_text: l.name.trim(), type: l.deposit ? 'deposit' : 'product', quantity: l.quantity ?? 1, unit_price: l.price,
          line_total: lineTotal(l), discounts: [], source_rows: [],
          product_id: l.deposit ? undefined : known(l.name)?.id, category_id: l.deposit || known(l.name) ? undefined : l.category || undefined,
        })),
      } as unknown as ReceiptJson
      const r = await api.manual(data)
      await nav({ to: '/receipts/$id', params: { id: String(r.id) } })
    } catch (e) { toastError(e) } finally { setBusy(false) }
  }

  const field = 'flex flex-col gap-1 text-xs text-muted'
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">Beleg manuell erfassen</h1>
      <section className="card grid gap-3 sm:grid-cols-2 [&>*]:min-w-0">
        <label className={field}>Markt
          <select className="input" aria-label="Markt" value={market} onChange={e => setMarket(e.target.value)}>
            <option value="">Markt wählen…</option>
            {(markets.data ?? []).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
            <option value={NEW}>Neuer Markt…</option>
          </select>
          {market === NEW && <input className="input" aria-label="Name des Markts" placeholder="Name des Markts" autoFocus
                                    value={marketName} onChange={e => setMarketName(e.target.value)} />}
        </label>
        <label className={field}>Datum
          <input type="date" className="input" aria-label="Datum" value={date} onChange={e => setDate(e.target.value)} />
        </label>
      </section>

      <datalist id="manual-products">{products.data?.map(p => <option key={p.id} value={p.name} />)}</datalist>
      <ul className="space-y-3">
        {lines.map((l, i) => {
          const product = l.deposit ? undefined : known(l.name)
          return (
            <li key={i} className="card space-y-3">
              <div className="flex items-end gap-2">
                <label className={`${field} min-w-0 flex-1`}>{l.deposit ? 'Pfand' : 'Produkt'}
                  <input className="input w-full" list={l.deposit ? undefined : 'manual-products'} aria-label="Produkt"
                         placeholder="z. B. Vollmilch" value={l.name} onChange={e => set(i, { name: e.target.value })} />
                </label>
                <button className="btn-light !px-2.5" aria-label="Zeile löschen" onClick={() => setLines(ls => ls.filter((_, j) => j !== i))}>
                  <Icon name="trash" /></button>
              </div>
              {!l.deposit && l.name.trim() && (product
                ? <p className="flex items-center gap-1.5 break-words text-xs text-muted"><Icon name="tag" className="size-3.5 shrink-0" />{product.category_path}</p>
                : <div className="space-y-1">
                    <div className="flex items-center gap-1.5 text-xs text-muted">Neues Produkt · Kategorie
                      <Hint text="Ohne Kategorie ordnet die KI das Produkt nach dem Speichern ein; unsichere Fälle landen in Prüfen." /></div>
                    <CategoryPicker categories={cats.data ?? []} value={l.category} onChange={c => set(i, { category: c })} />
                  </div>)}
              <div className="grid grid-cols-3 items-end gap-2">
                <label className={field}>Menge<NumCell label="Menge" className="!border-line" value={l.quantity} onChange={v => set(i, { quantity: v })} /></label>
                <label className={field}>Einzelpreis<NumCell label="Einzelpreis" money className="!border-line" value={l.price} onChange={v => set(i, { price: v })} /></label>
                <div className="pb-2 text-right text-sm font-medium tabular-nums">{eur(lineTotal(l))}</div>
              </div>
            </li>)
        })}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button className="btn-light gap-1" onClick={() => setLines(ls => [...ls, newLine()])}><Icon name="plus" />Zeile</button>
        <button className="btn-light gap-1" onClick={() => setLines(ls => [...ls, newLine(true)])}><Icon name="plus" />Pfand</button>
      </div>

      <div className="sticky bottom-[4.75rem] z-10 flex items-center gap-2 rounded-2xl border border-line bg-[#0f1523] px-3 py-2.5 shadow-2xl shadow-black/50 md:bottom-3">
        <span className="text-sm"><span className="text-muted">Σ</span> <b className="tabular-nums">{eur(sum)}</b></span>
        <button className="btn ml-auto gap-1 !px-5" disabled={busy || !storeName || !date || !filled.length} onClick={() => void save()}>
          {busy ? <Icon name="spinner" /> : <Icon name="check" />}Speichern</button>
      </div>
    </div>
  )
}
