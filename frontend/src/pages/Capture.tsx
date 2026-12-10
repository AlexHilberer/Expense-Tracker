import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { api, eur, type Upload, storeName } from '../api'
import { Avatar } from '../components/Avatar'
import { CaptureBox } from '../components/CaptureBox'
import { Icon } from '../components/Icon'
import { Menu } from '../components/Menu'
import { ProcessingQueue } from '../components/ProcessingQueue'
import { StatusPill } from '../components/Status'
import { toast, toastError } from '../components/Toast'
import { UploadDownloads, UploadError } from '../components/UploadFiles'
import { flush, list, remove, subscribe, type Queued } from '../queue'

const day = (iso: string) => new Date(iso).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

function UploadRow({ u, refetch }: { u: Upload; refetch: () => void }) {
  const doc = u.documents[0]
  const act = (p: Promise<unknown>, done: string) => void p.then(() => { toast(done, { kind: 'ok' }); refetch() }, toastError)
  return (
    <li className="flex items-center gap-3 py-2.5">
      {doc ? <img src={`/api/documents/${doc.id}/thumb`} alt="" loading="lazy" onError={e => { e.currentTarget.style.visibility = 'hidden' }}
                  className="h-12 w-9 shrink-0 rounded-md bg-white/5 object-cover object-top" />
           : <span className="grid h-12 w-9 shrink-0 place-items-center rounded-md bg-white/5 text-faint"><Icon name="file" /></span>}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-sm">
          {u.receipts.length ? u.receipts.map(r => (
            <Link key={r.id} to="/receipts/$id" params={{ id: String(r.id) }} search={r.status === 'needs_review' ? { review: true } : {}} className="link">
              {storeName(r.store, 'Beleg')} · {eur(r.total)}
            </Link>)) : u.stage === 'done' ? <span className="min-w-0 text-muted [overflow-wrap:anywhere]">{u.documents.map(x => x.filename).join(', ')}</span>
                                           : <span className="text-muted">Wird verarbeitet</span>}
        </div>
        <div className="flex flex-wrap items-center gap-x-2 text-xs text-faint">{day(u.created_at)}<UploadError u={u} /></div>
      </div>
      <Avatar who={u.added_by} />
      {u.status === 'failed' && <UploadDownloads u={u} />}
      <StatusPill status={u.stage !== 'done' ? 'processing' : u.receipts.some(r => r.status === 'needs_review') ? 'needs_review' : u.status} compact />
      <Menu items={[
        { label: 'Neu erkennen', icon: 'refresh', hidden: u.stage !== 'done' || u.status === 'duplicate_file',
          onClick: () => confirm('Neu erkennen? Korrekturen gehen verloren.') && act(api.reprocess(u.id), 'Wird neu erkannt') },
        { label: 'Löschen', icon: 'trash', danger: true,
          onClick: () => confirm('Upload samt Belegen löschen?') && act(api.deleteUpload(u.id), 'Gelöscht') },
      ]} />
    </li>
  )
}

export function Capture() {
  const [queue, setQueue] = useState<Queued[]>([])
  useEffect(() => { const up = () => void list().then(setQueue); up(); return subscribe(up) }, [])
  const uploads = useQuery({ queryKey: ['uploads'], queryFn: api.uploads,
                             refetchInterval: q => (q.state.data ?? []).some(u => u.stage !== 'done') ? 2000 : 15000 })
  const stuck = queue.filter(q => q.error)
  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">Uploads</h1>
      <CaptureBox />
      <ProcessingQueue />
      {queue.length > 0 && (
        <div className="card flex items-center gap-3 text-sm">
          <Icon name="clock" className="text-cyan-300" />
          <span className="flex-1">{queue.length} warten auf Upload</span>
          <button className="btn-light gap-1" onClick={() => void flush()}><Icon name="refresh" />Erneut</button>
        </div>)}
      {stuck.map(q => (
        <div key={q.id} className="warn-box flex items-center gap-3 text-sm">
          <Icon name="error" className="text-rose-300" />
          <span className="flex-1">Upload abgelehnt · {q.files.length} Datei(en)</span>
          <button className="link text-xs" onClick={() => void remove(q.id)}>Entfernen</button>
        </div>))}
      <div className="card">
        <h2 className="card-title mb-1">Letzte Uploads</h2>
        <ul className="divide-y divide-line">
          {(uploads.data ?? []).map(u => <UploadRow key={u.id} u={u} refetch={() => void uploads.refetch()} />)}
        </ul>
      </div>
    </div>
  )
}
