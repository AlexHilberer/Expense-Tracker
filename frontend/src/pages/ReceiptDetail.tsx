import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams, useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, eur, fmtDate, type Receipt, type ReceiptJson, storeName } from '../api'
import { Avatar } from '../components/Avatar'
import { DatePrompt } from '../components/DatePrompt'
import { DuplicateCard } from '../components/DuplicateCard'
import { Icon } from '../components/Icon'
import { MarketSelect } from '../components/MarketSelect'
import { Menu } from '../components/Menu'
import { StatusPill } from '../components/Status'
import { toast, toastError } from '../components/Toast'
import { Workspace } from './receipt/Workspace'

export type ReceiptSearch = { review?: boolean }

export function ReceiptDetail() {
  const { id } = useParams({ from: '/receipts/$id' })
  const { review } = useSearch({ from: '/receipts/$id' })
  const rid = Number(id)
  const qc = useQueryClient()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['receipt', rid], queryFn: () => api.receipt(rid) })
  const queue = useQuery({ queryKey: ['review'], queryFn: api.review, enabled: !!review })
  const done = (r: Receipt) => { qc.setQueryData(['receipt', rid], r); void qc.invalidateQueries({ queryKey: ['review'] }) }

  const goNext = async () => {
    const fresh = await qc.fetchQuery({ queryKey: ['review'], queryFn: api.review, staleTime: 0 })
    const ids = fresh.receipts.map(r => r.id)
    const next = ids[ids.indexOf(rid) + 1] ?? ids.find(x => x !== rid)
    if (next) await nav({ to: '/receipts/$id', params: { id: String(next) }, search: { review: true } })
    else await nav({ to: '/review', search: { finished: true } })
  }
  const [pickMarket, setPickMarket] = useState(false)
  const act = useMutation({
    mutationFn: (f: () => Promise<Receipt>) => f(),
    onSuccess: r => { done(r); if (review && r.status !== 'needs_review') void goNext() },
    onError: toastError,
  })
  const r = q.data
  if (!r) return <p className="text-muted">{q.error ? 'Beleg nicht gefunden' : 'Lädt…'}</p>

  const save = async (data: ReceiptJson, dirty: boolean) => {
    if (dirty || !r.verified) done(await api.correct(rid, data))
    toast(dirty ? 'Gespeichert' : 'Bestätigt', { kind: 'ok' })
    await qc.invalidateQueries()
    if (review) await goNext()
  }
  const ids = queue.data?.receipts.map(x => x.id) ?? []
  const pos = ids.indexOf(rid)

  const aside = (
    <>
      {!r.date && <DatePrompt receiptId={rid} uploadDate={r.upload_date} onDone={done} />}
      {(r.duplicate_of || r.duplicate_candidates.length > 0) && r.duplicate_resolution === null && r.status !== 'duplicate' && (
        <DuplicateCard receipt={r} busy={act.isPending} onResolve={(res, cand) => act.mutate(() => api.duplicate(rid, res, cand))} />
      )}
      {r.status === 'duplicate' && (
        <div className="warn-box flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          <span className="min-w-0 flex-1">Als Duplikat markiert · zählt nicht</span>
          <button className="btn-light" disabled={act.isPending} onClick={() => act.mutate(() => api.duplicate(rid, 'bought_twice'))}>
            <Icon name="check" />Doch zählen</button>
        </div>
      )}
    </>
  )

  return (
    <div className="space-y-4">
      {review && (
        <div className="flex items-center gap-3 rounded-xl border border-violet-400/25 bg-violet-500/10 px-3 py-2 text-sm">
          <Link to="/review" className="text-muted hover:text-ink" aria-label="Prüfen beenden"><Icon name="close" /></Link>
          <span className="font-medium text-violet-200">Prüfen</span>
          {pos >= 0 && <span className="tabular-nums text-muted">{pos + 1} / {ids.length}</span>}
          <button className="ml-auto flex items-center gap-1 text-muted hover:text-ink" onClick={() => void goNext()}>Später<Icon name="right" /></button>
        </div>)}
      <header className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="break-words text-2xl font-semibold tracking-tight md:text-3xl">{storeName(r.store)}</h1>
            <StatusPill status={r.status} />
            {r.verified && <span className="badge bg-emerald-400/15 text-emerald-300"><Icon name="check" className="size-3" />Bestätigt</span>}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-muted">
            <span>{r.date ? fmtDate(r.date) : 'ohne Datum'}{r.date_source === 'fallback' && ' (Upload)'}</span>·
            <b className="text-ink">{eur(r.total, r.currency)}</b>
            {r.segment > 0 && <>· <span>Bon {r.segment + 1}</span></>}
            {r.added_by?.name && <span className="flex items-center gap-1">· <Avatar who={r.added_by} className="!size-5" />{r.added_by.name.split(' ')[0]}</span>}
          </div>
          {pickMarket && r.store && (
            <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
              <span className="break-words">„{r.store.name}“ gehört zu</span>
              <MarketSelect storeId={r.store.id} marketId={r.store.market_id} />
              <button className="link" onClick={() => setPickMarket(false)}>Fertig</button>
            </div>)}
        </div>
        <Menu items={[
          { label: 'Markt ändern', icon: 'edit', hidden: !r.store, onClick: () => setPickMarket(true) },
          { label: 'Zweitmeinung', icon: 'sparkles', hidden: !r.has_second_opinion, onClick: () => act.mutate(() => api.useSecondOpinion(rid)) },
          { label: 'Neu erkennen', icon: 'refresh', hidden: !r.upload_id,
            onClick: () => confirm('Neu erkennen? Korrekturen gehen verloren.') && void api.reprocess(r.upload_id!).then(() => nav({ to: '/' }), toastError) },
          { label: 'Debug', icon: 'bug', onClick: () => void nav({ to: '/receipts/$id/debug', params: { id } }) },
          { label: 'Löschen', icon: 'trash', danger: true,
            onClick: () => confirm('Beleg löschen?') && void api.deleteReceipt(rid).then(() => { toast('Gelöscht', { kind: 'ok' }); return review ? goNext() : nav({ to: '/receipts' }) }, toastError) },
        ]} />
      </header>
      <Workspace key={rid} receipt={r} initial={r.json} onSave={save} onSaved={done} aside={aside}
                 saveLabel="Speichern" confirmLabel={!r.verified ? 'Bestätigen' : review ? 'Weiter' : undefined} />
    </div>
  )
}
