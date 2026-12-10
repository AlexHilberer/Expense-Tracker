import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from '@tanstack/react-router'
import { useState } from 'react'
import { api, eur, fmtAmount, fmtDate, perUnit, storeName } from '../api'
import { Markets } from './products/Markets'
import { ProductTree } from './products/ProductTree'
import { openAssistant } from '../components/Assistant'
import { Chart } from '../components/Chart'
import { Icon } from '../components/Icon'

export function Products() {
  const [q, setQ] = useState('')
  const [tab, setTab] = useState<'catalog' | 'markets'>('catalog')
  const list = useQuery({ queryKey: ['products', 'all'], queryFn: () => api.products(undefined, 5000) })
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories })
  const needle = q.trim().toLowerCase()
  const shown = (list.data ?? []).filter(p => !needle || p.name.toLowerCase().includes(needle))
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2"><h1 className="mr-auto text-2xl font-semibold tracking-tight md:text-3xl">Produkte</h1>
        <div className="seg"><button aria-pressed={tab === 'catalog'} onClick={() => setTab('catalog')}>Katalog</button>
          <button aria-pressed={tab === 'markets'} onClick={() => setTab('markets')}>Märkte</button></div></div>
      {tab === 'markets' ? <Markets /> : <>
      <div className="flex items-center gap-2">
        <input className="input min-w-0 flex-1 sm:max-w-60" placeholder="Produkt suchen" aria-label="Produkt suchen" value={q} onChange={e => setQ(e.target.value)} />
        <button className="btn-light !px-2.5" aria-label="Assistent öffnen" onClick={() => openAssistant({}, 'Katalog')}><Icon name="sparkles" className="text-violet-300" /></button></div>
      {cats.data && <ProductTree categories={cats.data} products={shown} allNames={(list.data ?? []).map(p => p.name)} searching={!!needle} />}
      </>}
    </div>
  )
}

export function ProductDetail() {
  const { id } = useParams({ from: '/products/$id' })
  const q = useQuery({ queryKey: ['product', Number(id)], queryFn: () => api.product(Number(id)) })
  const p = q.data
  if (!p) return <p>Lädt…</p>
  // compare prices only within one unit (kg / l / pcs); the most common unit is charted
  const unit = [...p.totals].sort((a, b) => b.purchases - a.purchases)[0]?.unit ?? 'pcs'
  const pts = p.history.filter(h => h.date && h.amount_unit === unit && h.unit_price_normalized !== null)
  const stores = [...new Set(pts.map(h => storeName(h.store, '?')))]
  return (
    <div className="space-y-4">
      <Link to="/products" className="text-sm link">← Produkte</Link>
      <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">{p.name}</h1>
      <p className="text-sm text-muted">{p.category_path}</p>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {p.totals.map(t => (
          <div key={t.unit} className="card">
            <div className="text-xs text-muted">Ø Preis pro {perUnit(t.unit).slice(2)}</div>
            <div className="text-2xl md:text-3xl font-semibold tracking-tight">{eur(t.avg_price)}<span className="text-base text-muted">{perUnit(t.unit).slice(1)}</span></div>
          </div>))}
      </div>
      <div className="card">
        <h2 className="card-title mb-2">Bezahlter Preis pro {perUnit(unit).slice(2)}, nach Markt</h2>
        <Chart option={{
          tooltip: { trigger: 'item', valueFormatter: v => `${eur(Number(v))}${perUnit(unit).slice(1)}` },
          legend: { top: 0 }, grid: { left: 8, right: 8, top: 36, bottom: 4, containLabel: true },
          xAxis: { type: 'time' }, yAxis: { type: 'value', scale: true },
          series: stores.map(s => ({ name: s, type: 'line' as const, symbolSize: 8,
            data: pts.filter(h => (storeName(h.store, '?')) === s).map(h => [h.date, h.unit_price_normalized]) })),
        }} />
      </div>
      <div className="card overflow-x-auto"><table className="tbl">
        <thead><tr><th>Datum</th><th>Markt</th><th>Wie gedruckt</th><th className="text-right">Menge</th><th className="text-right">Listenpreis</th><th className="text-right">Bezahlt</th><th className="text-right">Pro Einheit</th><th>Rabatt</th></tr></thead>
        <tbody>{[...p.history].reverse().map(h => (
          <tr key={h.item_id}><td><Link to="/receipts/$id" params={{ id: String(h.receipt_id) }} className="link">{fmtDate(h.date)}</Link></td>
            <td>{storeName(h.store, '')}</td><td>{h.raw_text}</td>
            <td className="text-right whitespace-nowrap">{h.count && h.count !== 1 && h.pack_size ? `${h.count} × ` : ''}{fmtAmount(h.pack_size ?? h.amount, h.amount_unit)}</td>
            <td className="text-right">{eur(h.list_price)}</td><td className="text-right">{eur(h.paid_price)}</td>
            <td className="text-right whitespace-nowrap">{eur(h.unit_price_normalized)}{perUnit(h.amount_unit).slice(1)}</td>
            <td className="text-xs text-emerald-300">{h.discounts.map(d => `${d.raw_text} ${eur(d.amount)}`).join(', ')}</td></tr>))}
        </tbody></table></div>
    </div>
  )
}
