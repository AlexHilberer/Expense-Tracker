import type { ECharts, EChartsOption } from 'echarts'
import { useEffect, useRef } from 'react'

// Categorical order validated for CVD separation against the card surface (#121826); never cycle or reorder.
export const SERIES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
export const GHOST = '#5b6378'

const THEME = {
  color: SERIES,
  backgroundColor: 'transparent',
  textStyle: { color: '#8b93a7', fontFamily: 'inherit' },
  legend: { textStyle: { color: '#c3c9d6' }, icon: 'roundRect', itemWidth: 10, itemHeight: 10 },
  tooltip: {
    backgroundColor: 'rgba(18,24,38,0.96)', borderColor: 'rgba(255,255,255,0.08)', borderWidth: 1,
    textStyle: { color: '#e6e9f2' }, extraCssText: 'border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.4);',
  },
  categoryAxis: { axisLine: { lineStyle: { color: 'rgba(255,255,255,0.12)' } }, axisTick: { show: false },
                  axisLabel: { color: '#8b93a7' }, splitLine: { show: false } },
  valueAxis: { axisLine: { show: false }, axisLabel: { color: '#5b6378' },
               splitLine: { lineStyle: { color: 'rgba(255,255,255,0.05)' } } },
  timeAxis: { axisLine: { lineStyle: { color: 'rgba(255,255,255,0.12)' } }, axisLabel: { color: '#8b93a7' },
              splitLine: { show: false } },
  line: { symbolSize: 8, lineStyle: { width: 2 } },
  bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
}

// ECharts is ~1 MB: loaded on first chart, not with the app shell.
let loading: Promise<typeof import('echarts')> | undefined
const loadEcharts = () => loading ??= import('echarts').then(e => { e.registerTheme('nacht', THEME); return e })

export function Chart({ option, height = 280, onClick }: { option: EChartsOption; height?: number; onClick?: (p: any) => void }) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)
  const latest = useRef(option)
  latest.current = option
  const click = useRef(onClick)
  click.current = onClick
  useEffect(() => {
    let disposed = false
    let ro: ResizeObserver | undefined
    void loadEcharts().then(echarts => {
      if (disposed || !el.current) return
      chart.current = echarts.init(el.current, 'nacht')
      chart.current.on('click', p => click.current?.(p))
      chart.current.setOption(latest.current, true)
      ro = new ResizeObserver(() => chart.current?.resize())
      ro.observe(el.current)
    })
    return () => { disposed = true; ro?.disconnect(); chart.current?.dispose(); chart.current = null }
  }, [])
  useEffect(() => { chart.current?.setOption(option, true) }, [option])
  return <div ref={el} style={{ height }} className={onClick ? 'cursor-pointer' : undefined} />
}
