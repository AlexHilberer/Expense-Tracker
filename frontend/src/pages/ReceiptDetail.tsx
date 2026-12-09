import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams, useSearch } from '@tanstack/react-router'
import { api, eur, fmtDate, type Receipt, type ReceiptJson } from '../api'
import { DatePrompt } from '../components/DatePrompt'
import { StatusBadge } from '../components/Status'
import { Workspace } from './receipt/Workspace'

export type ReceiptSearch = { review?: boolean }

async function nextToReview(current: number): Promise<number | null> {
  const queue = (await api.review()).receipts.map(r => r.id).filter(id => id !== current)
  return queue[0] ?? null
}

export function ReceiptDetail() {
  const { id } = useParams({ from: '/receipts/$id' })
  const { review } = useSearch({ from: '/receipts/$id' })
  const rid = Number(id)
  const qc = useQueryClient()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['receipt', rid], queryFn: () => api.receipt(rid) })
  const done = (r: Receipt) => { qc.setQueryData(['receipt', rid], r); void qc.invalidateQueries({ queryKey: ['review'] }) }
  const act = useMutation({ mutationFn: (f: () => Promise<Receipt>) => f(), onSuccess: done })
  const r = q.data
  if (!r) return <p>{q.error ? String(q.error) : 'Lädt…'}</p>

  const goNext = async () => {
    const next = await nextToReview(rid)
    if (next) await nav({ to: '/receipts/$id', params: { id: String(next) }, search: { review: true } })
    else await nav({ to: '/review' })
  }
  const save = async (data: ReceiptJson) => {
    done(await api.correct(rid, data))
    await qc.invalidateQueries()
    if (review) await goNext()
  }

  const aside = (
    <>
      {review && (
        <div className="flex items-center gap-2 rounded-xl border border-violet-400/25 bg-violet-500/10 px-3 py-2 text-sm">
          <span className="text-violet-200">Prüfmodus</span><span className="text-muted">– nach dem Speichern geht es zum nächsten Beleg.</span>
          <button className="ml-auto link text-xs" onClick={() => void goNext()}>Überspringen →</button>
        </div>
      )}
      {!r.date && (
        <div className="warn-box"><DatePrompt receiptId={rid} uploadDate={r.upload_date} onDone={done} /></div>
      )}
      {r.duplicate_of && r.duplicate_resolution === null && r.status !== 'duplicate' && (
        <div className="warn-box text-sm">
          Sieht aus wie <Link to="/receipts/$id" params={{ id: String(r.duplicate_of.id) }} className="link">#{r.duplicate_of.id}</Link> ({r.duplicate_of.store?.name}, {fmtDate(r.duplicate_of.date)}, {eur(r.duplicate_of.total)}).
          {r.duplicate_level === 'tse' ? ' Gleiche TSE-Transaktion → sicher derselbe Einkauf.' : ' Wirklich zweimal gekauft?'}
          <div className="mt-2 flex gap-2">
            <button className="btn" onClick={() => act.mutate(() => api.duplicate(rid, 'same_purchase'))}>Derselbe Einkauf (diesen ignorieren)</button>
            <button className="btn-light" onClick={() => act.mutate(() => api.duplicate(rid, 'bought_twice'))}>Zweimal gekauft</button>
          </div>
        </div>
      )}
    </>
  )

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">{r.store?.name ?? 'Unbekannter Markt'}</h1>
        <StatusBadge status={r.status} />
        {r.verified && <span className="badge bg-emerald-400/15 text-emerald-300">bestätigt</span>}
        <span className="text-sm text-muted">{r.date ? fmtDate(r.date) : 'ohne Datum'} · <b className="text-ink">{eur(r.total, r.currency)}</b>
          {r.date_source === 'user' && ' · Datum von dir'}{r.date_source === 'fallback' && ' · Upload-Datum'}
          {r.segment > 0 && ` · Bon ${r.segment + 1} im Foto`}</span>
        <div className="ml-auto flex flex-wrap gap-2">
          {r.has_second_opinion && <button className="btn-light" onClick={() => act.mutate(() => api.useSecondOpinion(rid))}>Zweitmeinung übernehmen</button>}
          {!r.verified && r.status === 'done' && <button className="btn-light" onClick={() => act.mutate(() => api.confirm(rid))}>Ohne Änderung bestätigen</button>}
          <Link to="/receipts/$id/debug" params={{ id }} className="btn-light">Debug</Link>
          {r.upload_id && <button className="btn-light" onClick={() => confirm('Erkennung neu ausführen? Korrekturen an diesem Beleg werden ersetzt.') && void api.reprocess(r.upload_id!).then(() => nav({ to: '/capture' }))}>Neu erkennen</button>}
          <button className="btn-light !text-rose-300" onClick={() => confirm('Diesen Beleg löschen?') && void api.deleteReceipt(rid).then(() => nav({ to: '/receipts' }))}>Löschen</button>
        </div>
      </header>
      <Workspace key={rid} receipt={r} initial={r.json} onSave={save} onSaved={done} aside={aside}
                 saveLabel={review ? 'Speichern & weiter' : 'Speichern & bestätigen'} />
    </div>
  )
}
