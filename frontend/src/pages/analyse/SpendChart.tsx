import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api, eur, eur0 } from '../../api'
import { Chart, GHOST, SERIES } from '../../components/Chart'
import { days, iso, monthName, parseIso, PREV_LABEL, range, shift, WEEKDAYS, type Period } from '../../period'

function buckets(p: Period): Date[] {
  if (p.kind === 'year') return Array.from({ length: 12 }, (_, m) => new Date(p.from.getFullYear(), m, 1))
  return days(p)
}

function tick(p: Period, d: Date) {
  if (p.kind === 'week') return `${WEEKDAYS[(d.getDay() + 6) % 7]} ${d.getDate()}.`
  if (p.kind === 'month') return String(d.getDate())
  return monthName(d.getMonth()).slice(0, 3)
}

export function SpendChart({ period, selected, onPick, height = 300, compact = false }: {
  period: Period; selected: string | null; onPick: (bucket: string | null) => void; height?: number; compact?: boolean
}) {
  const granularity = period.kind === 'year' ? 'month' as const : 'day' as const
  const prev = useMemo(() => shift(period, -1), [period])
  const cur = useQuery({ queryKey: ['ts', granularity, range(period)], queryFn: () => api.timeseries({ granularity, ...range(period) }) })
  const old = useQuery({ queryKey: ['ts', granularity, range(prev)], queryFn: () => api.timeseries({ granularity, ...range(prev) }) })
  const option = useMemo(() => {
    const today = parseIso(undefined)
    const b = buckets(period), pb = buckets(prev)
    const byDate = (rows: { bucket: string; total: number }[] | undefined) => new Map((rows ?? []).map(r => [r.bucket, r.total]))
    const c = byDate(cur.data), o = byDate(old.data)
    const keys = b.map(iso)
    return {
      tooltip: { trigger: 'axis' as const, axisPointer: { type: 'shadow' as const, shadowStyle: { color: 'rgba(255,255,255,0.04)' } },
                 valueFormatter: (v: unknown) => v === null || v === undefined ? '–' : eur(Number(v)) },
      legend: { top: 0, right: 0, itemWidth: 12, itemHeight: 12, data: ['Ausgaben', PREV_LABEL[period.kind]] },
      grid: { left: 8, right: 8, top: compact ? 28 : 36, bottom: 4, containLabel: true },
      xAxis: { type: 'category' as const, data: b.map(d => tick(period, d)), axisLabel: { interval: period.kind === 'month' ? 2 : 0 } },
      yAxis: { type: 'value' as const, axisLabel: { formatter: (v: number) => eur0(v) } },
      series: [
        { name: PREV_LABEL[period.kind], type: 'bar' as const, z: 1, barWidth: '40%', barMaxWidth: period.kind === 'week' ? 40 : 18,
          itemStyle: { color: GHOST, opacity: 0.3, borderRadius: [4, 4, 0, 0] },
          data: b.map((_, i) => (i < pb.length ? (o.get(iso(pb[i])) ?? 0) : null)) },
        { name: 'Ausgaben', type: 'bar' as const, z: 2, barGap: '-70%', barWidth: '40%', barMaxWidth: period.kind === 'week' ? 40 : 18,
          data: keys.map((k, i) => ({
            value: b[i] > today ? null : (c.get(k) ?? 0),
            itemStyle: { color: { type: 'linear' as const, x: 0, y: 0, x2: 0, y2: 1,
                                  colorStops: [{ offset: 0, color: '#5aa7f5' }, { offset: 1, color: SERIES[0] }] },
                         opacity: selected && selected !== k ? 0.35 : 1 },
          })) },
      ],
    }
  }, [cur.data, old.data, period, prev, selected, compact])

  return (
    <Chart height={height} option={option} onClick={p => {
      const k = iso(buckets(period)[p.dataIndex])
      if (p.seriesName === 'Ausgaben') onPick(selected === k ? null : k)
    }} />
  )
}
