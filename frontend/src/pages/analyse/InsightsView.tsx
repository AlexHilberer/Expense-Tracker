// Price history of a chosen selection plus findings you wouldn't think to look for: the cheaper store, weekly rhythm, new products.
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useMemo, type ReactNode } from 'react'
import { api, eur, fmtDate } from '../../api'
import { Hint } from '../../components/Hint'
import { Chart, SERIES } from '../../components/Chart'
import { Kpi } from '../../components/Kpi'
import { ProductSelect } from './ProductSelect'
import { defaultRange, iso, isoWeek, monthName, parseIso, periodOf, range, WEEKDAYS } from '../../period'

const WEEKDAY_NAMES = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
const UNIT: Record<string, string> = { kg: 'kg', l: 'l', pcs: 'Stk' }

function Section({ title, sub, hint, children }: { title: string; sub?: string; hint?: string; children: ReactNode }) {
  return (
    <section className="card">
      <div className="mb-3 flex flex-wrap items-center gap-x-2"><h2 className="card-title">{title}</h2>{hint && <Hint text={hint} />}{sub && <span className="card-sub">{sub}</span>}</div>
      {children}
    </section>
  )
}

const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted">{children}</p>

function PriceHistory({ from, to }: { from: string; to: string }) {
  const s = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  const products = (s.pids ?? '').split(',').filter(Boolean).map(Number)
  const days = (parseIso(to).getTime() - parseIso(from).getTime()) / 864e5
  const granularity = days > 120 ? 'month' : 'week'
  const selected = !!s.pcat || products.length > 0
  const q = useQuery({ queryKey: ['prices', s.pcat, s.pids, from, to, granularity], enabled: selected,
                       queryFn: () => api.prices({ category_id: s.pcat, product_ids: products, granularity, date_from: from, date_to: to }) })
  const d = selected ? q.data : undefined
  const unit = d?.unit ? UNIT[d.unit] ?? d.unit : ''
  const option = useMemo(() => ({
    tooltip: { trigger: 'axis' as const, valueFormatter: (v: unknown) => `${eur(Number(v))} /${unit}` },
    legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 4, containLabel: true },
    xAxis: { type: 'category' as const, data: (d?.series ?? []).map(p => granularity === 'week' ? `KW ${isoWeek(parseIso(p.bucket)).week}` : `${monthName(parseIso(p.bucket).getMonth()).slice(0, 3)} ${p.bucket.slice(2, 4)}`) },
    yAxis: { type: 'value' as const, scale: true, axisLabel: { formatter: (v: number) => eur(v) } },
    series: [
      { name: 'Normalpreis', type: 'line' as const, data: (d?.series ?? []).map(p => p.normal), symbolSize: 8, lineStyle: { width: 2, color: SERIES[0] }, itemStyle: { color: SERIES[0] } },
      { name: 'mit Rabatt', type: 'line' as const, data: (d?.series ?? []).map(p => p.paid), symbolSize: 8, lineStyle: { width: 2, type: 'dashed' as const, color: SERIES[0] }, itemStyle: { color: SERIES[0] } },
    ],
  }), [d, unit, granularity])

  return (
    <Section title="Preisentwicklung" sub={d?.products ? `${d.products} ${d.products === 1 ? "Produkt" : "Produkte"} · pro ${unit}` : undefined}
             hint="Durchschnittspreis pro kg, l oder Stück der Auswahl. Normalpreis = ohne Rabatte; gestrichelt = was du tatsächlich bezahlt hast.">
      <ProductSelect category={s.pcat} products={products}
                     onChange={(pcat, ids) => navigate({ search: x => ({ ...x, pcat, pids: ids.length ? ids.join(',') : undefined }), replace: true })} />
      {!selected ? <Empty>Produkt oder Kategorie wählen</Empty>
        : !d?.series.length ? <Empty>{q.isLoading ? 'Lädt…' : 'Keine Käufe mit Menge im Zeitraum.'}</Empty>
        : <>
            <div className="mt-3"><Chart height={260} option={option} /></div>
            {d.skipped > 0 && <p className="mt-1 text-xs text-faint">{d.skipped} Käufe in anderer Einheit nicht eingerechnet</p>}
            <h3 className="mb-2 mt-4 text-xs font-medium uppercase tracking-wide text-muted">Günstigster Markt für die Auswahl</h3>
            <ul className="divide-y divide-line">
              {d.stores.map((st, n) => (
                <li key={st.store} className="flex items-baseline gap-2 py-1.5 text-sm">
                  <span className={`min-w-0 flex-1 break-words ${n === 0 && d.stores.length > 1 ? 'font-medium text-down' : ''}`}>{st.store}</span>
                  <span className="whitespace-nowrap text-xs text-muted">{st.purchases}×</span>
                  <span className="w-20 whitespace-nowrap text-right">{eur(st.normal)}</span>
                  <span className="w-24 whitespace-nowrap text-right text-xs text-muted">mit Rabatt {eur(st.paid)}</span>
                </li>))}
            </ul>
          </>}
    </Section>
  )
}

export function InsightsView() {
  const s = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  const today = parseIso(undefined)
  const from = s.from ?? defaultRange(today).date_from, to = s.to ?? iso(today)
  const q = useQuery({ queryKey: ['insights', from, to], queryFn: () => api.insights({ date_from: from, date_to: to }) })
  const d = q.data
  const quick = [
    ['Seit Vormonat', defaultRange(today)], ['30 Tage', { date_from: iso(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29)), date_to: iso(today) }],
    ['3 Monate', { date_from: iso(new Date(today.getFullYear(), today.getMonth() - 2, 1)), date_to: iso(today) }],
    ['6 Monate', { date_from: iso(new Date(today.getFullYear(), today.getMonth() - 5, 1)), date_to: iso(today) }],
    ['Jahr', range(periodOf('year', today))],
  ] as const
  const best = d ? d.weekdays.reduce((a, b) => (b.total > a.total ? b : a), d.weekdays[0]) : null
  const potential = d ? d.store_compare.reduce((sum, c) => sum + c.saving, 0) : 0
  const option = useMemo(() => ({
    tooltip: { trigger: 'axis' as const, axisPointer: { type: 'shadow' as const, shadowStyle: { color: 'rgba(255,255,255,0.04)' } },
               formatter: (p: unknown) => { const w = d?.weekdays[(p as { dataIndex: number }[])[0].dataIndex]; return w ? `${WEEKDAY_NAMES[w.weekday]}<br/>${eur(w.total)} · ${w.receipts} Einkäufe` : '' } },
    grid: { left: 8, right: 8, top: 10, bottom: 4, containLabel: true },
    xAxis: { type: 'category' as const, data: WEEKDAYS },
    yAxis: { type: 'value' as const, axisLabel: { formatter: (v: number) => `${v} €` } },
    series: [{ type: 'bar' as const, barMaxWidth: 36, itemStyle: { color: SERIES[0], borderRadius: [4, 4, 0, 0] }, data: (d?.weekdays ?? []).map(w => w.total) }],
  }), [d])

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Einblicke</h2>
          <p className="text-sm text-muted">{fmtDate(from)} – {fmtDate(to)}</p>
        </div>
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
          {quick.map(([l, r]) => (
            <button key={l} className="btn-light shrink-0 whitespace-nowrap aria-pressed:border-violet-400/50 aria-pressed:bg-violet-500/20" aria-pressed={from === r.date_from && to === r.date_to}
                    onClick={() => navigate({ search: x => ({ ...x, from: r.date_from, to: r.date_to }), replace: true })}>{l}</button>))}
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 md:gap-4 lg:grid-cols-4">
        <Kpi label="Ø Einkauf" value={eur(d?.basket.avg_total)} hint={`${d?.basket.receipts ?? 0} Einkäufe`} />
        <Kpi label="Artikel pro Einkauf" value={d?.basket.avg_items?.toLocaleString('de-DE') ?? '–'} />
        <Kpi label="Einkäufe pro Woche" value={d?.basket.per_week.toLocaleString('de-DE') ?? '–'} />
        <Kpi label="Größter Einkauf" value={eur(d?.basket.biggest?.total)}
             hint={d?.basket.biggest && <Link to="/receipts/$id" params={{ id: String(d.basket.biggest.id) }} className="link">{d.basket.biggest.store} · {fmtDate(d.basket.biggest.date)}</Link>} />
      </section>

      <PriceHistory from={from} to={to} />

      <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
        <Section title="Wochentage" sub={best && best.total > 0 ? `Top: ${WEEKDAY_NAMES[best.weekday]}` : undefined}>
          <Chart height={220} option={option} />
        </Section>
        <Section title="Neu im Sortiment" sub={d ? `${d.new_products.count} neu` : undefined}>
          {d?.new_products.top.length ? (
            <ul className="space-y-1.5">
              {d.new_products.top.map(p => (
                <li key={p.product_id} className="flex items-baseline gap-2 text-sm">
                  <Link to="/products/$id" params={{ id: String(p.product_id) }} className="min-w-0 flex-1 break-words link">{p.name}</Link>
                  <span className="text-xs text-muted">{fmtDate(p.first_bought)}</span><span className="w-16 text-right">{eur(p.spent)}</span>
                </li>))}
            </ul>
          ) : <Empty>Keine neuen Produkte im Zeitraum.</Empty>}
        </Section>
      </div>

      <Section title="Günstigster Markt" sub={potential > 0 ? `bis ${eur(potential)} sparbar` : undefined} hint="Produkte, die du in mehreren Märkten gekauft hast, nach Normalpreis ohne Rabatte – grün ist der günstigste.">
        {d?.store_compare.length ? (
          <ul className="divide-y divide-line">
            {d.store_compare.map(c => (
              <li key={c.product_id} className="py-2 text-sm">
                <div className="flex items-baseline gap-2">
                  <Link to="/products/$id" params={{ id: String(c.product_id) }} className="min-w-0 flex-1 break-words link">{c.name}</Link>
                  <span className="whitespace-nowrap text-xs text-muted">bis zu {eur(c.saving)} sparbar</span>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-xs">
                  {c.stores.map(st => (
                    <span key={st.store} className={`whitespace-nowrap ${st.store === c.cheapest ? 'font-medium text-down' : 'text-muted'}`}>{st.store} {eur(st.avg)}/{UNIT[c.unit] ?? c.unit}</span>))}
                </div>
              </li>))}
          </ul>
        ) : <Empty>Noch kein Preisvergleich möglich</Empty>}
      </Section>

    </div>
  )
}
