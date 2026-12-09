import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { api, eur, fmtDate } from '../api'
import { StatusBadge } from '../components/Status'

const SOURCE: Record<string, string> = { pdf: 'PDF', manual: 'manuell', demo: 'Demo' }

export function Receipts() {
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const list = useQuery({ queryKey: ['receipts', status, q], queryFn: () => api.receipts({ status, q, limit: 200 }) })
  const nav = useNavigate()
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 items-center">
        <h1 className="text-2xl md:text-3xl font-semibold tracking-tight mr-auto">Belege</h1>
        <input className="input" placeholder="Artikeltext suchen…" value={q} onChange={e => setQ(e.target.value)} />
        <select className="input" value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">alle</option><option value="done">fertig</option><option value="needs_review">zu prüfen</option><option value="duplicate">Duplikate</option>
        </select>
        <Link to="/receipts/new" className="btn-light">+ Manuell</Link>
      </div>
      <div className="card overflow-x-auto">
        <table className="tbl">
          <thead><tr><th>Datum</th><th>Markt</th><th className="text-right">Summe</th><th>Positionen</th><th>Status</th></tr></thead>
          <tbody>{(list.data ?? []).map(r => (
            <tr key={r.id} className="cursor-pointer hover:bg-white/5" onClick={() => nav({ to: '/receipts/$id', params: { id: String(r.id) } })}>
              <td className="whitespace-nowrap">{r.date ? fmtDate(r.date) : '?'}</td>
              <td>{r.store?.name ?? '?'} <div className="text-xs text-faint">{r.store?.address}</div></td>
              <td className="text-right font-medium">{eur(r.total, r.currency)}</td>
              <td>{r.items}{r.items_to_review > 0 && <span className="ml-1 badge bg-amber-400/15 text-amber-300">{r.items_to_review} unsicher</span>}</td>
              <td className="whitespace-nowrap"><StatusBadge status={r.status} /> {r.verified && <span className="text-emerald-300" title="von dir bestätigt">✓</span>} {SOURCE[r.source] && <span className="text-xs text-faint">{SOURCE[r.source]}</span>}</td>
            </tr>))}
          </tbody>
        </table>
        {list.data?.length === 0 && <p className="text-sm text-muted p-4">Noch keine Belege. <Link to="/capture" className="link">Jetzt erfassen</Link>.</p>}
      </div>
    </div>
  )
}
