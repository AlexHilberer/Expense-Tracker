import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { api, eur, fmtDate } from '../api'
import { reasonText, StatusBadge } from '../components/Status'

export function Review() {
  const q = useQuery({ queryKey: ['review'], queryFn: api.review })
  const d = q.data
  const empty = d && !d.receipts.length && !d.uploads.length
  return (
    <div className="space-y-4">
      <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">Prüfen</h1>
      {empty && <p className="card text-sm">Alles erledigt – nichts zu prüfen. <Link to="/" className="link">Neuen Beleg erfassen</Link></p>}
      {!!d?.receipts.length && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="card-title">Belege prüfen ({d.receipts.length})</h2>
            <Link to="/receipts/$id" params={{ id: String(d.receipts[0].id) }} search={{ review: true }} className="btn ml-auto">Prüfung starten →</Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {d.receipts.map(r => {
              const reasons = r.review_reasons
              return (
                <Link key={r.id} to="/receipts/$id" params={{ id: String(r.id) }} search={{ review: true }}
                      className="card group flex gap-3 !p-3 transition hover:ring-1 hover:ring-violet-400/40">
                  <div className="h-28 w-20 shrink-0 overflow-hidden rounded-lg bg-white/5">
                    {r.thumb ? <img src={r.thumb} alt="" loading="lazy" className="h-full w-full object-cover object-top opacity-80 group-hover:opacity-100" />
                             : <div className="grid h-full place-items-center text-xs text-faint">{r.source === 'pdf' ? 'PDF' : '–'}</div>}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{r.store?.name ?? 'Unbekannter Markt'}</div>
                    <div className="text-sm text-muted">{r.date ? fmtDate(r.date) : <span className="text-rose-300">ohne Datum</span>} · {eur(r.total)}</div>
                    <ul className="mt-2 space-y-0.5 text-xs">
                      {reasons.slice(0, 3).map((x, i) => <li key={i} className="flex gap-1.5"><span className={x.kind === 'duplicate' ? 'text-violet-300' : x.kind === 'products' ? 'text-amber-300' : 'text-rose-300'}>●</span><span className="line-clamp-1 text-muted">{reasonText(x)}</span></li>)}
                      {reasons.length > 3 && <li className="text-faint">+ {reasons.length - 3} weitere</li>}
                      
                    </ul>
                  </div>
                </Link>
              )
            })}
          </div>
        </section>)}
      {!!d?.uploads.length && (
        <div className="card">
          <h2 className="card-title mb-2">Uploads mit Problemen</h2>
          <ul className="text-sm space-y-1">{d.uploads.map(u => (
            <li key={u.id} className="flex flex-wrap items-center gap-2 [&>*]:min-w-0"><StatusBadge status={u.status} /> #{u.id} {u.documents.map(x => x.filename).join(', ')}
              <span className="text-xs text-rose-300 truncate">{u.error}</span>
              {u.status === 'failed' && <button className="btn-light ml-auto" onClick={() => void api.reprocess(u.id).then(() => q.refetch())}>neu verarbeiten</button>}
              <button className="text-xs text-rose-300" onClick={() => void api.deleteUpload(u.id).then(() => q.refetch())}>verwerfen</button>
            </li>))}
          </ul>
        </div>)}
    </div>
  )
}
