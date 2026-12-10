import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { api, eur, type Range } from '../../api'
import { WEEKDAYS } from '../../period'

export function ReceiptList({ range, title, onClear }: { range: Range; title: string; onClear?: () => void }) {
  const q = useQuery({ queryKey: ['receipts', range], queryFn: () => api.receipts({ ...range, limit: 40 }) })
  const rows = (q.data ?? []).filter(r => r.status !== 'duplicate')
  return (
    <div className="card flex flex-col">
      <div className="flex items-baseline gap-2">
        <h2 className="card-title">{title}</h2>
        <span className="card-sub">{rows.length} Belege</span>
        {onClear && <button className="ml-auto text-xs link" onClick={onClear}>alle anzeigen</button>}
      </div>
      <ul className="mt-3 -mx-2 max-h-[17rem] overflow-y-auto">
        {rows.map(r => {
          const d = r.date ? new Date(r.date + 'T00:00') : null
          return (
            <li key={r.id}>
              <Link to="/receipts/$id" params={{ id: String(r.id) }} className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-white/5">
                <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/5 text-center leading-none">
                  <div><div className="text-[10px] text-muted">{d ? WEEKDAYS[(d.getDay() + 6) % 7] : '?'}</div><div className="text-sm font-semibold">{d?.getDate() ?? '–'}</div></div>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="break-words text-sm">{r.store?.name ?? 'Unbekannter Markt'}</div>
                  <div className="text-xs text-muted">{r.items} Positionen{r.status === 'needs_review' ? ' · zu prüfen' : ''}</div>
                </div>
                <div className="text-sm font-medium">{eur(r.total)}</div>
              </Link>
            </li>
          )
        })}
        {!rows.length && <li className="py-8 text-center text-sm text-muted">{q.isLoading ? 'Lädt…' : 'Keine Einkäufe.'}</li>}
      </ul>
    </div>
  )
}
