import { useQuery } from '@tanstack/react-query'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { useMemo } from 'react'
import { api, eur, eur0, type TsRow } from '../../api'
import { Chart, GHOST, SERIES } from '../../components/Chart'
import { ExportMenu } from '../../components/ExportMenu'
import { iso, isoWeek, monthName, parseIso, periodOf, range } from '../../period'

import type { AnalyseSearch } from '../Analyse'

const OTHER = 'Sonstige'
const GRAN: [NonNullable<AnalyseSearch['g']>, string][] = [['day', 'Tag'], ['week', 'Woche'], ['month', 'Monat']]
const BY: [NonNullable<AnalyseSearch['by']>, string][] = [['category', 'Kategorien'], ['store', 'Märkte']]

function bucketLabel(b: string, g: AnalyseSearch['g']) {
  const d = parseIso(b)
  if (g === 'week') return `KW ${isoWeek(d).week}`
  if (g === 'month') return `${monthName(d.getMonth()).slice(0, 3)} ${String(d.getFullYear()).slice(2)}`
  return `${d.getDate()}.${d.getMonth() + 1}.`
}

/** Colour per entity from its all-time rank, so a different date range never repaints a series. */
function useColors(by: 'category' | 'store') {
  const all = useQuery({ queryKey: ['ts-all', by], queryFn: () => api.timeseries({ granularity: 'month', by }), staleTime: 60000 })
  return useMemo(() => {
    const sums = new Map<string, number>()
    for (const r of all.data ?? []) sums.set(r.key, (sums.get(r.key) ?? 0) + r.total)
    const top = [...sums].sort((a, b) => b[1] - a[1]).slice(0, SERIES.length - 1).map(([k]) => k)
    return new Map(top.map((k, i) => [k, SERIES[i]]))
  }, [all.data])
}

export function RangeView() {
  const s = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  const today = parseIso(undefined)
  const from = s.from ?? iso(new Date(today.getFullYear(), today.getMonth() - 2, 1)), to = s.to ?? iso(today)
  const g = s.g ?? 'week', by = s.by ?? 'category'
  const set = (patch: Partial<AnalyseSearch>) => navigate({ search: x => ({ ...x, ...patch }), replace: true })
  const q = useQuery({ queryKey: ['ts', g, by, from, to], queryFn: () => api.timeseries({ granularity: g, by, date_from: from, date_to: to }) })
  const colors = useColors(by)

  const { buckets, groups, keys } = useMemo(() => {
    const rows: TsRow[] = q.data ?? []
    const buckets = [...new Set(rows.map(r => r.bucket))].sort()
    const keys = new Map<string, { name: string; total: number; cells: Map<string, number> }>()
    for (const r of rows) {
      const k = keys.get(r.key) ?? { name: r.name, total: 0, cells: new Map() }
      k.total += r.total
      k.cells.set(r.bucket, (k.cells.get(r.bucket) ?? 0) + r.total)
      keys.set(r.key, k)
    }
    const groups = new Map<string, { color: string; cells: Map<string, number> }>()
    for (const [key, k] of [...keys].sort((a, b) => b[1].total - a[1].total)) {
      const color = colors.get(key)
      const name = color ? k.name : OTHER
      const grp = groups.get(name) ?? { color: color ?? GHOST, cells: new Map() }
      k.cells.forEach((v, b) => grp.cells.set(b, (grp.cells.get(b) ?? 0) + v))
      groups.set(name, grp)
    }
    if (groups.has(OTHER)) { const o = groups.get(OTHER)!; groups.delete(OTHER); groups.set(OTHER, o) }
    return { buckets, groups, keys: [...keys].sort((a, b) => b[1].total - a[1].total) }
  }, [q.data, colors])

  const total = keys.reduce((a, [, k]) => a + k.total, 0)
  const quick = [
    ['Diese Woche', range(periodOf('week', today)), 'day'], ['Dieser Monat', range(periodOf('month', today)), 'day'],
    ['Letzte 3 Monate', { date_from: iso(new Date(today.getFullYear(), today.getMonth() - 2, 1)), date_to: iso(today) }, 'week'],
    ['Jahr', range(periodOf('year', today)), 'month'],
  ] as const

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Freier Zeitraum</h2>
          <p className="text-sm text-muted">{bucketLabel(from, 'day')}{parseIso(from).getFullYear()} – {bucketLabel(to, 'day')}{parseIso(to).getFullYear()} · {eur(total)}</p>
        </div>
        <ExportMenu range={{ date_from: from, date_to: to }} />
        <div className="-mx-1 flex max-w-full gap-2 overflow-x-auto px-1 pb-1">
          {quick.map(([l, r, gr]) => (
            <button key={l} className="btn-light shrink-0 whitespace-nowrap aria-pressed:border-violet-400/50 aria-pressed:bg-violet-500/20" aria-pressed={from === r.date_from && to === r.date_to}
                    onClick={() => set({ from: r.date_from, to: r.date_to, g: gr })}>{l}</button>
          ))}
        </div>
      </header>

      <div className="card flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm text-muted">Von <input type="date" className="input" value={from} max={to} onChange={e => e.target.value && set({ from: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm text-muted">Bis <input type="date" className="input" value={to} min={from} onChange={e => e.target.value && set({ to: e.target.value })} /></label>
        <div className="seg">{GRAN.map(([k, l]) => <button key={k} aria-pressed={g === k} onClick={() => set({ g: k })}>{l}</button>)}</div>
        <div className="seg">{BY.map(([k, l]) => <button key={k} aria-pressed={by === k} onClick={() => set({ by: k })}>{l}</button>)}</div>
      </div>

      <div className="card">
        <h2 className="card-title">Ausgaben nach {by === 'category' ? 'Kategorie' : 'Markt'}</h2>
        <Chart height={360} option={{
          tooltip: { trigger: 'axis', axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(255,255,255,0.04)' } }, valueFormatter: v => eur(Number(v)) },
          legend: { top: 0, type: 'scroll' }, grid: { left: 8, right: 8, top: 40, bottom: 4, containLabel: true },
          xAxis: { type: 'category', data: buckets.map(b => bucketLabel(b, g)) },
          yAxis: { type: 'value', axisLabel: { formatter: (v: number) => eur0(v) } },
          series: [...groups].map(([name, grp]) => ({
            name, type: 'bar', stack: 'sum', barMaxWidth: 36, itemStyle: { color: grp.color, borderColor: '#121826', borderWidth: 1, borderRadius: 0 },
            emphasis: { focus: 'series' }, data: buckets.map(b => +(grp.cells.get(b) ?? 0).toFixed(2)),
          })),
        }} />
      </div>

      <div className="card overflow-x-auto">
        <h2 className="card-title mb-2">Tabelle</h2>
        <table className="tbl whitespace-nowrap">
          <thead><tr><th className="sticky left-0 bg-surface">{by === 'category' ? 'Kategorie' : 'Markt'}</th><th className="text-right">Summe</th><th className="text-right">Anteil</th>
            {buckets.map(b => <th key={b} className="text-right">{bucketLabel(b, g)}</th>)}</tr></thead>
          <tbody>
            {keys.map(([key, k]) => (
              <tr key={key} className="hover:bg-white/5">
                <td className="sticky left-0 bg-surface"><span className="mr-2 inline-block size-2.5 rounded-sm align-middle" style={{ background: colors.get(key) ?? GHOST }} />{k.name}</td>
                <td className="text-right font-medium">{eur(k.total)}</td>
                <td className="text-right text-muted">{total ? Math.round((k.total / total) * 100) : 0} %</td>
                {buckets.map(b => <td key={b} className="text-right text-muted">{k.cells.get(b) ? eur(k.cells.get(b)) : '·'}</td>)}
              </tr>
            ))}
            {!keys.length && <tr><td colSpan={3} className="py-8 text-center text-muted">{q.isLoading ? 'Lädt…' : 'Keine Ausgaben in diesem Zeitraum.'}</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
