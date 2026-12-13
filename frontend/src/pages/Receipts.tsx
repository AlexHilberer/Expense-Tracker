import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, eur, storeName } from '../api'
import { Avatar } from '../components/Avatar'
import { Icon } from '../components/Icon'
import { StatusPill } from '../components/Status'
import { rangeText } from '../period'

const SOURCE: Record<string, string> = { pdf: 'PDF', manual: 'Manuell', demo: 'Demo' }
type Filter = '' | 'needs_review' | 'duplicate' | 'mine'
/** Drill-down from a market or category bar: its receipts in a date range. */
export type ReceiptsSearch = { market?: string; cat?: string; from?: string; to?: string }

export function Receipts() {
  const [filter, setFilter] = useState<Filter>('')
  const [q, setQ] = useState('')
  const me = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const sub = me?.user?.sub
  const drill = useSearch({ from: '/receipts' })
  const nav = useNavigate({ from: '/receipts' })
  const isDrill = !!(drill.market || drill.cat)
  const markets = useQuery({ queryKey: ['markets'], queryFn: api.markets, staleTime: 30000, enabled: !!drill.market })
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories, enabled: !!drill.cat })
  const params = isDrill
    ? { market_id: drill.market, category_id: drill.cat, date_from: drill.from, date_to: drill.to, limit: 500 }
    : { status: filter === 'mine' ? '' : filter, added_by: filter === 'mine' ? sub : undefined, q, limit: 200 }
  const list = useQuery({ queryKey: ['receipts', params], queryFn: () => api.receipts(params) })
  const drillName = drill.market ? markets.data?.find(m => String(m.id) === drill.market)?.name : cats.data?.find(c => c.id === drill.cat)?.name
  const drillSum = (list.data ?? []).reduce((s, r) => s + ((drill.cat ? r.category_total : r.total) ?? 0), 0)
  const chips: [Filter, string][] = [['', 'Alle'], ['needs_review', 'Prüfen'], ['duplicate', 'Duplikate'], ...(sub ? [['mine', 'Von mir'] as [Filter, string]] : [])]
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <h1 className="mr-auto text-2xl font-semibold tracking-tight md:text-3xl">Belege</h1>
        <Link to="/receipts/new" className="btn-light gap-1"><Icon name="plus" />Manuell</Link>
      </div>
      {isDrill ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex min-w-0 items-center gap-1.5 rounded-full border border-violet-400/50 bg-violet-500/20 py-1 pl-3 pr-1 text-sm">
            <Icon name={drill.market ? 'store' : 'tag'} className="size-4 shrink-0" />
            <span className="break-words">{drillName ?? '…'}{drill.from && drill.to ? ` · ${rangeText(drill.from, drill.to)}` : ''}</span>
            <button className="grid size-7 shrink-0 place-items-center text-muted" aria-label="Filter entfernen" onClick={() => void nav({ search: {} })}><Icon name="close" /></button>
          </span>
          <span className="text-sm text-muted">{list.data?.length ?? 0} Belege · Σ <b className="text-ink tabular-nums">{eur(drillSum)}</b></span>
        </div>
      ) : (
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-0 flex-1 basis-48">
          <Icon name="search" className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-faint" />
          <input className="input w-full !pl-8 !pr-8" placeholder="Artikel suchen" aria-label="Artikel suchen" value={q} onChange={e => setQ(e.target.value)} />
          {q && <button className="absolute right-1 top-1/2 grid size-7 -translate-y-1/2 place-items-center text-faint" aria-label="Suche leeren" onClick={() => setQ('')}><Icon name="close" /></button>}
        </div>
        <div className="flex gap-1 overflow-x-auto">
          {chips.map(([k, l]) => (
            <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}
                    className={`whitespace-nowrap rounded-full border px-3 py-1.5 text-sm ${filter === k ? 'border-violet-400/50 bg-violet-500/20 text-ink' : 'border-line text-muted'}`}>{l}</button>))}
        </div>
      </div>)}
      <div className="card !p-2">
        <ul className="divide-y divide-line">
          {(list.data ?? []).map(r => (
            <li key={r.id}>
              <Link to="/receipts/$id" params={{ id: String(r.id) }} className="flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-white/5">
                <div className="w-12 shrink-0 text-center text-xs leading-tight text-muted">
                  {r.date ? <><div className="text-base font-semibold text-ink">{r.date.slice(8, 10)}</div>{new Date(r.date).toLocaleDateString('de-DE', { month: 'short' }).replace('.', '')}</> : <Icon name="calendar" className="mx-auto text-rose-300" />}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="break-words font-medium">{storeName(r.store)}</div>
                  <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                    <span>{r.items} Pos.</span>
                    {r.items_to_review > 0 && <span className="flex items-center gap-1 text-amber-300"><Icon name="tag" className="size-3" />{r.items_to_review}</span>}
                    {SOURCE[r.source] && <span>{SOURCE[r.source]}</span>}
                    {r.verified && <span className="flex items-center gap-0.5 text-emerald-300"><Icon name="check" className="size-3" />bestätigt</span>}
                  </div>
                </div>
                <Avatar who={r.added_by} />
                <div className="text-right">
                  <div className="font-medium tabular-nums">{eur(r.total, r.currency)}</div>
                  {r.category_total != null && <div className="whitespace-nowrap text-xs text-muted">davon {eur(r.category_total, r.currency)}</div>}
                  {r.status !== 'done' && <StatusPill status={r.status} compact />}
                </div>
              </Link>
            </li>))}
        </ul>
        {list.data?.length === 0 && (
          <p className="flex flex-col items-center gap-2 p-6 text-sm text-muted">
            <Icon name="receipts" className="size-6" />Keine Belege{filter || q || isDrill ? ' für diesen Filter' : ''}
            {!filter && !q && !isDrill && <Link to="/" className="link">Beleg erfassen</Link>}
          </p>)}
      </div>
    </div>
  )
}
