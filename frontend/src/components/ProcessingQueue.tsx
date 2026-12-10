// What is happening with my photos right now: local queue + server pipeline, then one summary line.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, eur, type Upload } from '../api'
import { list, subscribe, type Queued } from '../queue'
import { Avatar } from './Avatar'
import { Icon } from './Icon'
import { toast } from './Toast'
import { stageText, UploadSteps } from './UploadSteps'

function useLocalQueue() {
  const [items, setItems] = useState<Queued[]>([])
  useEffect(() => { const up = () => void list().then(setItems); up(); return subscribe(up) }, [])
  return items
}

function Thumb({ src }: { src: string | null }) {
  return src ? <img src={src} alt="" className="h-12 w-9 shrink-0 rounded-md object-cover object-top" />
             : <span className="grid h-12 w-9 shrink-0 place-items-center rounded-md bg-white/5 text-faint"><Icon name="file" /></span>
}

function LocalRow({ q }: { q: Queued }) {
  const url = useMemo(() => q.files[0]?.type.startsWith('image/') ? URL.createObjectURL(q.files[0]) : null, [q])
  useEffect(() => () => { if (url) URL.revokeObjectURL(url) }, [url])
  return (
    <li className="flex items-center gap-3 py-2">
      <Thumb src={url} />
      <div className="min-w-0 flex-1">
        <div className={`text-sm ${q.error ? 'text-rose-300' : ''}`}>{q.error ? 'Upload abgelehnt' : stageText('local')}</div>
        {!q.error && <UploadSteps stage="local" />}
      </div>
    </li>
  )
}

function ServerRow({ u }: { u: Upload }) {
  const doc = u.documents.find(d => d.mime.startsWith('image/'))
  return (
    <li className="flex items-center gap-3 py-2">
      <Thumb src={doc ? `/api/documents/${doc.id}/thumb` : null} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-sm">
          <Icon name="spinner" className="size-3.5 text-cyan-300" />{stageText(u.stage, u.queue_position)}
        </div>
        <UploadSteps stage={u.stage} />
      </div>
      <Avatar who={u.added_by} />
    </li>
  )
}

function announce(u: Upload) {
  if (u.status === 'failed') return toast('Beleg nicht lesbar', { kind: 'error', to: '/capture' })
  if (u.status === 'duplicate_file') return toast('Foto schon hochgeladen', { kind: 'warn' })
  const r = u.receipts[0]
  if (u.receipts.some(x => x.status === 'needs_review'))
    return toast(`${r?.store?.name ?? 'Beleg'} prüfen`, { kind: 'warn', to: `/receipts/${r.id}`, search: { review: true } })
  toast(`${r?.store?.name ?? 'Beleg'} · ${eur(r?.total ?? null)}`, { kind: 'ok', to: r ? `/receipts/${r.id}` : undefined })
}

export function ProcessingQueue() {
  const local = useLocalQueue()
  const qc = useQueryClient()
  const active = useQuery({ queryKey: ['uploads', 'active'], queryFn: api.activeUploads,
                            refetchInterval: q => (q.state.data?.running.length || local.length) ? 2000 : 15000 })
  const running = active.data?.running ?? []
  const seen = useRef<Set<number> | null>(null)
  useEffect(() => {
    if (!active.data) return
    const now = new Set(active.data.running.map(u => u.id))
    if (seen.current) {
      const done = active.data.finished.filter(u => seen.current!.has(u.id) && !now.has(u.id))
      done.forEach(announce)
      if (done.length) void qc.invalidateQueries()
    }
    seen.current = now
  }, [active.data, qc])

  const r = active.data?.recent
  const total = r ? r.done + r.review + r.failed : 0
  if (!local.length && !running.length && !total) return null
  return (
    <section className="card !py-3" aria-label="Verarbeitung">
      {(local.length > 0 || running.length > 0) && (
        <ul className="divide-y divide-line">
          {local.map(q => <LocalRow key={q.id} q={q} />)}
          {running.map(u => <ServerRow key={u.id} u={u} />)}
        </ul>)}
      {total > 0 && (
        <div className={`flex items-center gap-3 text-sm ${local.length || running.length ? 'mt-2 border-t border-line pt-3' : ''}`}>
          <span className="text-faint">24 h</span>
          {r!.done > 0 && <span className="flex items-center gap-1 text-emerald-300"><Icon name="check" />{r!.done}</span>}
          {r!.review > 0 && <Link to="/review" className="flex items-center gap-1 text-amber-300"><Icon name="alert" />{r!.review} prüfen</Link>}
          {r!.failed > 0 && <span className="flex items-center gap-1 text-rose-300"><Icon name="error" />{r!.failed}</span>}
          <Link to="/capture" className="ml-auto flex items-center gap-1 text-muted hover:text-ink">Uploads<Icon name="right" /></Link>
        </div>)}
    </section>
  )
}
