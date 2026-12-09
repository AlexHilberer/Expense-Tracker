// Findings you wouldn't think to look for: regular buys, price moves, the cheaper store, weekly rhythm, new products.
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useMemo, type ReactNode } from 'react'
import { api, eur, fmtDate, type PriceMove } from '../../api'
import { Chart, SERIES } from '../../components/Chart'
import { Kpi } from '../../components/Kpi'
import { iso, parseIso, periodOf, range, WEEKDAYS } from '../../period'

const WEEKDAY_NAMES = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
const UNIT: Record<string, string> = { kg: 'kg', l: 'l', pcs: 'Stk' }

function Section({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return (
    <section className="card">
      <div className="mb-3 flex flex-wrap items-baseline gap-x-2"><h2 className="card-title">{title}</h2>{sub && <span className="card-sub">{sub}</span>}</div>
      {children}
    </section>
  )
}

const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted">{children}</p>

function Moves({ rows, kind }: { rows: PriceMove[]; kind: 'up' | 'down' }) {
  if (!rows.length) return <Empty>Nichts {kind === 'up' ? 'teurer' : 'günstiger'} geworden.</Empty>
  return (
    <ul className="space-y-2">
      {rows.map(m => (
        <li key={m.product_id} className="flex items-baseline gap-2 text-sm">
          <Link to="/products/$id" params={{ id: String(m.product_id) }} className="min-w-0 flex-1 truncate link">{m.name}</Link>
          <span className="whitespace-nowrap text-xs text-muted">{eur(m.before)} → {eur(m.after)} /{UNIT[m.unit] ?? m.unit}</span>
          <span className={`w-14 text-right font-medium ${kind === 'up' ? 'text-up' : 'text-down'}`}>{m.percent > 0 ? '+' : '−'}{Math.abs(m.percent).toLocaleString('de-DE', { maximumFractionDigits: 0 })} %</span>
        </li>))}
    </ul>
  )
}

export function InsightsView() {
  const s = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  const today = parseIso(undefined)
  const from = s.from ?? iso(new Date(today.getFullYear(), today.getMonth() - 2, 1)), to = s.to ?? iso(today)
  const q = useQuery({ queryKey: ['insights', from, to], queryFn: () => api.insights({ date_from: from, date_to: to }) })
  const d = q.data
  const quick = [
    ['30 Tage', { date_from: iso(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29)), date_to: iso(today) }],
    ['3 Monate', { date_from: iso(new Date(today.getFullYear(), today.getMonth() - 2, 1)), date_to: iso(today) }],
    ['6 Monate', { date_from: iso(new Date(today.getFullYear(), today.getMonth() - 5, 1)), date_to: iso(today) }],
    ['Dieses Jahr', range(periodOf('year', today))],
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
        <div className="flex flex-wrap gap-2">
          {quick.map(([l, r]) => (
            <button key={l} className="btn-light" aria-pressed={from === r.date_from && to === r.date_to}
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

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Wochentage" sub={best && best.total > 0 ? `am meisten am ${WEEKDAY_NAMES[best.weekday]} (${eur(best.total)})` : undefined}>
          <Chart height={220} option={option} />
        </Section>
        <Section title="Regelmäßig gekauft" sub="mind. 3 Einkäufe">
          {d?.regular.length ? (
            <ul className="space-y-1.5">
              {d.regular.map(r => (
                <li key={r.product_id} className="flex items-baseline gap-2 text-sm">
                  <Link to="/products/$id" params={{ id: String(r.product_id) }} className="min-w-0 flex-1 truncate link">{r.name}</Link>
                  <span className="whitespace-nowrap text-xs text-muted">alle {r.every_days.toLocaleString('de-DE', { maximumFractionDigits: 0 })} Tage · {r.purchases}×</span>
                  <span className="w-16 text-right">{eur(r.spent)}</span>
                </li>))}
            </ul>
          ) : <Empty>Noch nichts mindestens dreimal gekauft.</Empty>}
        </Section>
      </div>

      <Section title="Preisänderungen" sub="Preis pro Einheit: frühere gegenüber späteren Käufen im Zeitraum, ab 5 %">
        <div className="grid gap-6 md:grid-cols-2">
          <div><h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Teurer geworden</h3><Moves rows={d?.price_changes.up ?? []} kind="up" /></div>
          <div><h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Günstiger geworden</h3><Moves rows={d?.price_changes.down ?? []} kind="down" /></div>
        </div>
      </Section>

      <Section title="Günstigster Markt" sub={potential > 0 ? `Sparpotenzial im Zeitraum: ${eur(potential)}` : 'Produkte, die du in mehreren Märkten gekauft hast'}>
        {d?.store_compare.length ? (
          <ul className="divide-y divide-line">
            {d.store_compare.map(c => (
              <li key={c.product_id} className="py-2 text-sm">
                <div className="flex items-baseline gap-2">
                  <Link to="/products/$id" params={{ id: String(c.product_id) }} className="min-w-0 flex-1 truncate link">{c.name}</Link>
                  <span className="whitespace-nowrap text-xs text-muted">bis zu {eur(c.saving)} sparbar</span>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-xs">
                  {c.stores.map(st => (
                    <span key={st.store} className={`whitespace-nowrap ${st.store === c.cheapest ? 'font-medium text-down' : 'text-muted'}`}>{st.store} {eur(st.avg)}/{UNIT[c.unit] ?? c.unit}</span>))}
                </div>
              </li>))}
          </ul>
        ) : <Empty>Noch kein Produkt in mehreren Märkten mit Preisunterschied gekauft.</Empty>}
      </Section>

      <Section title="Neu im Sortiment" sub={d ? `${d.new_products.count} Produkte zum ersten Mal gekauft` : undefined}>
        {d?.new_products.top.length ? (
          <ul className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
            {d.new_products.top.map(p => (
              <li key={p.product_id} className="flex items-baseline gap-2 text-sm">
                <Link to="/products/$id" params={{ id: String(p.product_id) }} className="min-w-0 flex-1 truncate link">{p.name}</Link>
                <span className="text-xs text-muted">{fmtDate(p.first_bought)}</span><span className="w-16 text-right">{eur(p.spent)}</span>
              </li>))}
          </ul>
        ) : <Empty>Keine neuen Produkte im Zeitraum.</Empty>}
      </Section>
    </div>
  )
}
