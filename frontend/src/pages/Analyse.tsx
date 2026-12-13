import { useNavigate, useSearch } from '@tanstack/react-router'
import type { PeriodKind } from '../period'
import { PeriodView } from './analyse/PeriodView'
import { InsightsView } from './analyse/InsightsView'
import { RangeView } from './analyse/RangeView'

export type AnalyseSearch = {
  view?: 'period' | 'range' | 'insights'
  p?: PeriodKind; d?: string; cat?: string; sel?: string                        // period view
  from?: string; to?: string; g?: 'day' | 'week' | 'month'; by?: 'category' | 'store'   // free range view
  cats?: string                                                                       // free range: chosen categories ('-' = none)
  pcat?: string; pids?: string                                                        // insights: price history selection
}

export function Analyse() {
  const { view = 'period' } = useSearch({ from: '/analyse' })
  const navigate = useNavigate({ from: '/analyse' })
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl md:text-3xl font-semibold tracking-tight mr-auto">Analyse</h1>
        <div className="seg">
          <button aria-pressed={view === 'period'} onClick={() => navigate({ search: s => ({ ...s, view: 'period' }), resetScroll: false })}>Übersicht</button>
          <button aria-pressed={view === 'range'} onClick={() => navigate({ search: s => ({ ...s, view: 'range' }), resetScroll: false })}>Frei</button>
          <button aria-pressed={view === 'insights'} onClick={() => navigate({ search: s => ({ ...s, view: 'insights' }), resetScroll: false })}>Einblicke</button>
        </div>
      </div>
      {view === 'range' ? <RangeView /> : view === 'insights' ? <InsightsView /> : <PeriodView />}
    </div>
  )
}
