// The one-tap way in: photograph (or pick) a receipt, upload, see it being read. Photos queue in IndexedDB first.
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useEffect, useMemo, useState } from 'react'
import { api, eur, type Upload } from '../api'
import { enqueue, list, subscribe } from '../queue'
import { Icon } from './Icon'

function uploadState(u: Upload) {
  if (u.status === 'queued' || u.status === 'processing') return { text: 'wird gelesen…', cls: 'text-cyan-300 animate-pulse' }
  if (u.status === 'failed') return { text: 'Fehler', cls: 'text-rose-300' }
  if (u.status === 'duplicate_file') return { text: 'schon vorhanden', cls: 'text-muted' }
  if (u.receipts.some(r => r.status === 'needs_review')) return { text: 'prüfen', cls: 'text-amber-300' }
  return { text: 'fertig', cls: 'text-emerald-300' }
}

export function CaptureBox({ recent = 3 }: { recent?: number }) {
  const [files, setFiles] = useState<File[]>([])
  const [waiting, setWaiting] = useState(0)
  const [dragging, setDragging] = useState(false)
  useEffect(() => { const up = () => void list().then(l => setWaiting(l.length)); up(); return subscribe(up) }, [])
  const uploads = useQuery({ queryKey: ['uploads'], queryFn: api.uploads, enabled: recent > 0,
                             refetchInterval: q => (q.state.data ?? []).some(u => u.status === 'queued' || u.status === 'processing') || waiting ? 2000 : 15000 })
  const previews = useMemo(() => files.map(f => ({ f, url: f.type.startsWith('image/') ? URL.createObjectURL(f) : null })), [files])
  useEffect(() => () => previews.forEach(p => p.url && URL.revokeObjectURL(p.url)), [previews])
  const add = (list: FileList | null) => list && setFiles(c => [...c, ...Array.from(list)])
  const send = async () => { await enqueue(files); setFiles([]); void uploads.refetch() }
  const drop = (e: React.DragEvent) => {
    e.preventDefault(); setDragging(false)
    add(e.dataTransfer.files)
  }
  return (
    <div className="card relative overflow-hidden ring-1 ring-violet-400/25">
      <div className="pointer-events-none absolute -top-24 left-1/2 size-72 -translate-x-1/2 rounded-full" style={{ background: 'radial-gradient(closest-side, rgb(124 58 237 / 0.22), transparent)' }} />
      <div className="relative space-y-3">
        {files.length === 0 ? (
          <div onDragOver={e => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={drop}
               className={`flex flex-col items-center gap-4 rounded-2xl border-2 border-dashed px-4 py-10 text-center transition-colors ${
                 dragging ? 'border-cyan-300 bg-cyan-400/10' : 'border-line hover:border-violet-400/50'}`}>
            <div className="grid size-14 place-items-center rounded-2xl bg-gradient-to-br from-violet-500 to-cyan-500 shadow-lg shadow-violet-900/40">
              <Icon name="capture" className="size-7 text-white" />
            </div>
            <label className="btn cursor-pointer !px-8 !py-4 !text-base">
              Beleg fotografieren
              <input type="file" className="hidden" accept="image/*" capture="environment" onChange={e => { add(e.target.files); e.target.value = '' }} />
            </label>
            <p className="text-sm text-muted">
              {dragging ? 'Loslassen zum Hinzufügen' : <>oder Fotos / PDF hierher ziehen · <label className="link cursor-pointer">Datei auswählen
                <input type="file" className="hidden" multiple accept="image/*,application/pdf" onChange={e => { add(e.target.files); e.target.value = '' }} />
              </label></>}
            </p>
          </div>
        ) : (
          <>
            <div className="flex justify-center gap-2 overflow-x-auto pb-1">
              {previews.map(({ f, url }, i) => (
                <div key={i} className="relative shrink-0">
                  {url ? <img src={url} className="h-28 rounded-lg border border-line" alt={f.name} />
                       : <div className="grid h-28 w-20 place-items-center rounded-lg border border-line p-1 text-center text-xs">PDF<br />{f.name}</div>}
                  <button className="absolute top-1 right-1 badge bg-black/70 text-white" aria-label="entfernen" onClick={() => setFiles(c => c.filter((_, k) => k !== i))}>✕</button>
                </div>))}
              <label className="grid h-28 w-20 shrink-0 cursor-pointer place-items-center rounded-lg border border-dashed border-line text-center text-xs text-muted hover:text-ink">
                + Foto<br />(langer Bon)
                <input type="file" accept="image/*" capture="environment" className="hidden" onChange={e => { add(e.target.files); e.target.value = '' }} />
              </label>
            </div>
            <div className="flex justify-center gap-2">
              <button className="btn !py-3 !px-8 flex-1 sm:flex-none" onClick={() => void send()}>Hochladen</button>
              <button className="btn-light" onClick={() => setFiles([])}>Abbrechen</button>
            </div>
          </>
        )}
        {waiting > 0 && <p className="text-xs text-cyan-300">{waiting} warten auf Upload – geht automatisch weiter, sobald der Server erreichbar ist.</p>}
        {recent > 0 && !!uploads.data?.length && (
          <ul className="space-y-1 border-t border-line pt-2 text-sm">
            {uploads.data.slice(0, recent).map(u => {
              const st = uploadState(u), r = u.receipts[0]
              const body = <>
                <span className="text-muted">{new Date(u.created_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}</span>
                <span className="min-w-0 flex-1 truncate">{r ? `${r.store?.name ?? 'Beleg'} · ${eur(r.total)}` : u.documents[0]?.filename}</span>
                <span className={`text-xs ${st.cls}`}>{st.text}</span>
              </>
              return <li key={u.id}>{r ? <Link to="/receipts/$id" params={{ id: String(r.id) }} search={r.status === 'needs_review' ? { review: true } : {}}
                                               className="flex items-center gap-3 rounded-lg px-1 py-2 hover:bg-white/5">{body}</Link>
                                         : <div className="flex items-center gap-3 px-1 py-2">{body}</div>}</li>
            })}
          </ul>
        )}
      </div>
    </div>
  )
}
