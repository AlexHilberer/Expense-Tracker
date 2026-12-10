// Ranked horizontal bars as plain HTML: one hue, value and change written next to each bar.
import { eur } from '../../api'
import { Delta } from '../../components/Kpi'

export type Rank = { id: string; name: string; total: number; before?: number; hint?: string; clickable?: boolean }

export function RankBars({ rows, onPick, empty = 'Keine Ausgaben in diesem Zeitraum.' }: { rows: Rank[]; onPick?: (r: Rank) => void; empty?: string }) {
  const max = Math.max(...rows.map(r => Math.abs(r.total)), 1)
  if (!rows.length) return <p className="py-10 text-center text-sm text-muted">{empty}</p>
  return (
    <ul className="space-y-1">
      {rows.map(r => (
        <li key={r.id}>
          <button disabled={!r.clickable} onClick={() => onPick?.(r)}
                  className="group w-full rounded-lg px-2 py-1.5 text-left enabled:hover:bg-white/5 disabled:cursor-default">
            <div className="flex items-baseline gap-2 text-sm">
              <span className="min-w-0 break-words">{r.name}</span>
              {r.hint && <span className="shrink-0 whitespace-nowrap text-xs text-faint">{r.hint}</span>}
              {r.clickable && <span className="text-faint opacity-0 group-hover:opacity-100 transition">›</span>}
              <span className="ml-auto shrink-0 font-medium">{eur(r.total)}</span>
              {r.before !== undefined && <span className="w-14 shrink-0 whitespace-nowrap text-right"><Delta now={r.total} before={r.before} /></span>}
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-white/5">
              <div className="h-full rounded-full bg-gradient-to-r from-[#338ced] to-cyan-400 transition-all duration-500"
                   style={{ width: `${Math.max(2, (Math.abs(r.total) / max) * 100)}%` }} />
            </div>
          </button>
        </li>
      ))}
    </ul>
  )
}
