import { useQuery } from '@tanstack/react-query'
import { Link, useSearch } from '@tanstack/react-router'
import { api, eur, fmtDate } from '../api'
import { Avatar } from '../components/Avatar'
import { Icon } from '../components/Icon'
import { Menu } from '../components/Menu'
import { reasonIcon, reasonText } from '../components/Status'
import { toast, toastError } from '../components/Toast'
import { UploadDownloads, UploadError } from '../components/UploadFiles'

export type ReviewSearch = { finished?: boolean }

export function Review() {
  const { finished } = useSearch({ from: '/review' })
  const q = useQuery({ queryKey: ['review'], queryFn: api.review })
  const d = q.data
  const empty = d && !d.receipts.length && !d.uploads.length
  const act = (p: Promise<unknown>, text: string) => void p.then(() => { toast(text, { kind: 'ok' }); void q.refetch() }, toastError)
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">Prüfen</h1>
        {!!d?.receipts.length && (
          <Link to="/receipts/$id" params={{ id: String(d.receipts[0].id) }} search={{ review: true }} className="btn ml-auto gap-1">
            Starten<span className="tabular-nums">({d.receipts.length})</span><Icon name="right" /></Link>)}
      </div>
      {empty && (
        <div className="card flex flex-col items-center gap-3 py-10 text-center">
          <span className="grid size-14 place-items-center rounded-full bg-emerald-400/15 text-emerald-300"><Icon name="check" className="size-7" /></span>
          <p className="text-lg font-semibold">{finished ? 'Alles geprüft' : 'Nichts zu prüfen'}</p>
          <Link to="/" className="link flex items-center gap-1"><Icon name="capture" />Neuer Beleg</Link>
        </div>)}
      {!!d?.receipts.length && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {d.receipts.map(r => (
            <Link key={r.id} to="/receipts/$id" params={{ id: String(r.id) }} search={{ review: true }}
                  className="card group flex gap-3 !p-3 transition hover:ring-1 hover:ring-violet-400/40">
              <div className="h-24 w-16 shrink-0 overflow-hidden rounded-lg bg-white/5">
                {r.thumb ? <img src={r.thumb} alt="" loading="lazy" className="h-full w-full object-cover object-top opacity-80 group-hover:opacity-100" />
                         : <div className="grid h-full place-items-center text-faint"><Icon name={r.source === 'pdf' ? 'file' : 'receipts'} /></div>}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1 break-words font-medium">{r.store?.name ?? 'Unbekannter Markt'}</div>
                  <Avatar who={r.added_by} />
                </div>
                <div className="text-sm text-muted">{r.date ? fmtDate(r.date) : 'ohne Datum'} · {eur(r.total)}</div>
                <ul className="mt-2 flex flex-wrap gap-1.5 text-xs">
                  {r.review_reasons.map((x, i) => {
                    const look = reasonIcon(x)
                    return <li key={i} className="badge bg-white/5 text-muted"><Icon name={look.icon} className={`size-3 ${look.cls}`} />{reasonText(x)}</li>
                  })}
                </ul>
              </div>
            </Link>))}
        </div>)}
      {!!d?.uploads.length && (
        <div className="card">
          <h2 className="card-title mb-1 flex items-center gap-2"><Icon name="error" className="text-rose-300" />Nicht lesbar</h2>
          <ul className="divide-y divide-line text-sm">{d.uploads.map(u => (
            <li key={u.id} className="flex items-center gap-3 py-2.5">
              {u.documents[0] && (
                <a href={u.documents[0].url} target="_blank" rel="noreferrer" className="shrink-0" aria-label="Datei ansehen">
                  <img src={`/api/documents/${u.documents[0].id}/thumb`} alt="" loading="lazy"
                       onError={e => { e.currentTarget.style.visibility = 'hidden' }}
                       className="h-12 w-9 rounded-md bg-white/5 object-cover object-top" />
                </a>)}
              <div className="min-w-0 flex-1">
                <div className="[overflow-wrap:anywhere]">{u.documents.map(x => x.filename).join(', ')}</div>
                <div className="flex flex-wrap items-center gap-x-2 text-xs text-faint">
                  {new Date(u.created_at).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}
                  <UploadError u={u} />
                </div>
              </div>
              <Avatar who={u.added_by} />
              <UploadDownloads u={u} />
              <Menu items={[
                { label: 'Neu erkennen', icon: 'refresh', hidden: u.status !== 'failed', onClick: () => act(api.reprocess(u.id), 'Wird neu erkannt') },
                { label: 'Verwerfen', icon: 'trash', danger: true, onClick: () => confirm('Upload verwerfen?') && act(api.deleteUpload(u.id), 'Verworfen') },
              ]} />
            </li>))}
          </ul>
        </div>)}
    </div>
  )
}
