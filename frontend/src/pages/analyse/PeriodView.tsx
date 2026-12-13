import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useMemo } from 'react'
import { api, eur, fmtAmount, type Category } from '../../api'
import { ExportMenu } from '../../components/ExportMenu'
import { Hint } from '../../components/Hint'
import { Icon } from '../../components/Icon'
import { Delta, Kpi } from '../../components/Kpi'
import { PeriodSwitcher } from '../../components/PeriodSwitcher'
import { comparison, days, elapsedDays, iso, monthName, parseIso, periodOf, PREV_LABEL, range, shift } from '../../period'
import type { AnalyseSearch } from '../Analyse'
import { CategoryPanel } from './CategoryPanel'
import { RankBars } from './RankBars'
import { ReceiptList } from './ReceiptList'
import { SpendChart } from './SpendChart'

export function PeriodView() {
  const search = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  const set = (patch: Partial<AnalyseSearch>) => navigate({ search: s => ({ ...s, ...patch }), replace: true, resetScroll: false })

  const period = useMemo(() => periodOf(search.p ?? 'week', parseIso(search.d)), [search.p, search.d])
  const cmpPeriod = useMemo(() => comparison(period), [period])
  const cur = range(period), cmp = range(cmpPeriod)
  const path = search.cat ? search.cat.split(',') : []

  const ov = useQuery({ queryKey: ['overview', cur], queryFn: () => api.overview(cur) })
  const ovPrev = useQuery({ queryKey: ['overview', cmp], queryFn: () => api.overview(cmp) })
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories })
  const top = useQuery({ queryKey: ['top', cur], queryFn: () => api.catItems({ limit: 8, ...cur }) })
  const byId = useMemo(() => Object.fromEntries((cats.data ?? []).map(c => [c.id, c])) as Record<string, Category>, [cats.data])

  const o = ov.data, op = ovPrev.data
  const elapsed = elapsedDays(period)
  const running = elapsed > 0 && elapsed < days(period).length
  const prevStores = new Map((op?.by_store ?? []).map(s => [s.store, s.total]))

  const sel = search.sel
  const selRange = sel ? (period.kind === 'year' ? range(periodOf('month', parseIso(sel))) : { date_from: sel, date_to: sel }) : null
  const selTitle = sel ? (period.kind === 'year' ? monthName(parseIso(sel).getMonth()) : parseIso(sel).toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' })) : ''

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <PeriodSwitcher period={period}
          onKind={k => set({ p: k, sel: undefined })}
          onShift={n => set({ d: iso(shift(period, n).from), sel: undefined })}
          onToday={() => set({ d: undefined, sel: undefined })} />
        <div className="flex flex-wrap items-center gap-2">
        <ExportMenu range={cur} />
        <button className="btn-light gap-1" aria-label="Zeitraum frei auswerten" onClick={() => set({ view: 'range', from: cur.date_from, to: cur.date_to, g: period.kind === 'year' ? 'month' : 'day', by: 'category' })}>
          <Icon name="filter" />Frei
        </button>
        </div>
      </header>

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
        <Kpi accent label="Ausgaben" value={eur(o?.total)}
             delta={o && op && <Delta now={o.total} before={op.total} />}
             hint={<>{PREV_LABEL[period.kind]}{running ? ' bis dahin' : ''}: {eur(op?.total)}</>} />
        <Kpi label="Einkäufe" value={String(o?.receipts ?? '–')}
             hint={<>Ø Bon {eur(o && o.receipts ? o.total / o.receipts : null)}</>} />
        <Kpi label="Ø pro Tag" value={o ? eur(o.total / Math.max(elapsed, 1)) : '–'} hint={`${elapsed} ${elapsed === 1 ? 'Tag' : 'Tage'}`} />
        <Kpi label="Gespart" value={eur(o?.discounts.saved)}
             hint={<>{o?.discounts.items ?? 0} reduziert{o && o.to_review > 0 && <> · <Link to="/review" className="link">{o.to_review} prüfen</Link></>}</>} />
      </section>

      <section className="grid gap-4 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="card lg:col-span-2">
          <div className="flex items-baseline gap-2">
            <h2 className="card-title">{period.kind === 'year' ? 'Ausgaben pro Monat' : 'Ausgaben pro Tag'}</h2>
            <Hint text="Balken antippen: die Einkäufe dieses Tages erscheinen daneben." />
          </div>
          <SpendChart period={period} selected={sel ?? null} onPick={b => set({ sel: b ?? undefined })} />
        </div>
        <ReceiptList range={selRange ?? cur} title={sel ? selTitle : 'Einkäufe'} onClear={sel ? () => set({ sel: undefined }) : undefined} />
      </section>

      <section className="grid gap-4 lg:grid-cols-3 [&>*]:min-w-0">
        <CategoryPanel cur={cur} cmp={cmp} path={path} cats={byId} onPath={p => set({ cat: p.length ? p.join(',') : undefined })} />
        <div className="card">
          <h2 className="card-title mb-3">Märkte</h2>
          <RankBars rows={(o?.by_store ?? []).map(s => ({ id: String(s.market_id ?? s.store), name: s.store, total: s.total, before: prevStores.get(s.store) ?? 0, clickable: !!s.market_id }))}
                    onPick={r => navigate({ to: '/receipts', search: { market: r.id, from: cur.date_from, to: cur.date_to } })} />
        </div>
        <div className="card">
          <h2 className="card-title mb-3">Top-Produkte</h2>
          <RankBars rows={(top.data ?? []).map(p => ({ id: String(p.product_id), name: p.name, total: p.total, clickable: true,
                                                      hint: [`${p.items}×`, fmtAmount(p.amount, p.amount_unit)].filter(Boolean).join(' · ') }))}
                    onPick={r => navigate({ to: '/products/$id', params: { id: r.id } })} />
        </div>
      </section>
    </div>
  )
}
