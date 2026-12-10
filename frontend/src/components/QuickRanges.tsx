import type { Range } from '../api'

export type QuickRange = { label: string; range: Range & { date_from: string; date_to: string }; granularity?: 'day' | 'week' | 'month' }

// Row of preset date ranges; the one matching the current range is highlighted.
export function QuickRanges({ ranges, from, to, onPick }: { ranges: QuickRange[]; from: string; to: string; onPick: (r: QuickRange) => void }) {
  return (
    <div className="-mx-1 flex min-w-0 gap-2 overflow-x-auto px-1 pb-1">
      {ranges.map(r => (
        <button key={r.label} className="btn-light shrink-0 whitespace-nowrap aria-pressed:border-violet-400/50 aria-pressed:bg-violet-500/20"
                aria-pressed={from === r.range.date_from && to === r.range.date_to} onClick={() => onPick(r)}>{r.label}</button>))}
    </div>
  )
}
