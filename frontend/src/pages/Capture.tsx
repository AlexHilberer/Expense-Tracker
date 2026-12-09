import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { api, eur } from '../api'
import { CaptureBox } from '../components/CaptureBox'
import { StatusBadge } from '../components/Status'
import { flush, list, remove, subscribe, type Queued } from '../queue'

export function Capture() {
  const [queue, setQueue] = useState<Queued[]>([])
  useEffect(() => { const up = () => void list().then(setQueue); up(); return subscribe(up) }, [])
  const uploads = useQuery({ queryKey: ['uploads'], queryFn: api.uploads,
                             refetchInterval: q => (q.state.data ?? []).some(u => u.status === 'queued' || u.status === 'processing') ? 2000 : 15000 })

  return (
    <div className="space-y-4 max-w-3xl">
      <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">Uploads</h1>
      <CaptureBox recent={0} />
      <p className="text-xs text-muted">Langer Bon? Mehrere Fotos von oben nach unten – sie werden ein Beleg. Mehrere Bons nebeneinander auf einem Foto werden automatisch getrennt.</p>

      {queue.length > 0 && (
        <div className="card">
          <div className="flex items-center mb-2"><h2 className="card-title mr-auto">Wartet auf Upload</h2><button className="btn-light" onClick={() => void flush()}>Jetzt erneut versuchen</button></div>
          <ul className="text-sm space-y-1">{queue.map(q => (
            <li key={q.id} className="flex flex-wrap items-center gap-2 [&>*]:min-w-0">
              <span>{new Date(q.added).toLocaleString('de-DE')} · {q.files.length} Datei(en)</span>
              {q.error && <span className="text-rose-300 text-xs">{q.error}</span>}
              <button className="ml-auto text-xs text-rose-300" onClick={() => void remove(q.id)}>entfernen</button>
            </li>))}
          </ul>
          <p className="text-xs text-muted mt-2">Uploads laufen automatisch weiter, sobald der Server erreichbar ist (App muss geöffnet sein).</p>
        </div>
      )}

      <div className="card">
        <h2 className="card-title mb-2">Letzte Uploads</h2>
        <ul className="divide-y divide-line">
          {(uploads.data ?? []).map(u => (
            <li key={u.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm [&>*]:min-w-0">
              <span className="whitespace-nowrap text-muted">{new Date(u.created_at).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}</span>
              <StatusBadge status={u.status} />
              {u.error && <span className="text-xs text-rose-300">{u.error.slice(0, 120)}</span>}
              <span className="flex flex-wrap gap-x-3">
                {u.receipts.map(r => (
                  <Link key={r.id} to="/receipts/$id" params={{ id: String(r.id) }} className="link">
                    {r.store?.chain ?? r.store?.name ?? '?'} {eur(r.total)} <StatusBadge status={r.status} />
                  </Link>))}
              </span>
              <span className="ml-auto flex gap-3 whitespace-nowrap">
                {(u.status === 'failed' || u.status === 'done') && <button className="text-xs link" onClick={() => void api.reprocess(u.id).then(() => uploads.refetch())}>neu verarbeiten</button>}
                <button className="text-xs text-rose-300" onClick={() => confirm('Upload samt Belegen löschen?') && void api.deleteUpload(u.id).then(() => uploads.refetch())}>löschen</button>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
