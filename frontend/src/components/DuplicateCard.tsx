// "Is this the same purchase?" – the receipt next to its look-alike, two clear answers.
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { eur, fmtDate, type Receipt, type ReceiptSummary, storeName } from '../api'
import { Avatar } from './Avatar'
import { Hint } from './Hint'
import { Icon } from './Icon'

const WHY: Record<string, { text: string; hint: string }> = {
  tse: { text: 'Gleiche Kassen-Nr.', hint: 'Beide Bons haben dieselbe TSE-Transaktion – das ist sicher derselbe Einkauf.' },
  fuzzy: { text: 'Gleicher Tag & Betrag', hint: 'Gleicher Markt, gleicher Tag, gleicher Betrag. Vielleicht zweimal fotografiert – oder wirklich zweimal gekauft.' },
  nodate: { text: 'Gleicher Betrag', hint: 'Auf diesem Bon fehlt das Datum. Ein anderer Bon hat denselben Markt und Betrag.' },
}

function Side({ r, label, link }: { r: ReceiptSummary | Receipt; label: string; link?: boolean }) {
  const body = (
    <div className="flex gap-3">
      {r.thumb ? <img src={r.thumb} alt="" className="h-20 w-14 shrink-0 rounded-md object-cover object-top" />
               : <span className="grid h-20 w-14 shrink-0 place-items-center rounded-md bg-white/5 text-faint"><Icon name="receipts" /></span>}
      <div className="min-w-0 text-sm">
        <div className="text-[11px] uppercase tracking-wide text-faint">{label}</div>
        <div className="break-words font-medium">{storeName(r.store, 'Beleg')}</div>
        <div className="text-muted">{r.date ? fmtDate(r.date) : 'ohne Datum'}</div>
        <div className="flex items-center gap-2"><b>{eur(r.total)}</b>{'items' in r && typeof r.items === 'number' && <span className="text-xs text-faint">{r.items} Pos.</span>}<Avatar who={r.added_by} /></div>
      </div>
    </div>
  )
  return link ? <Link to="/receipts/$id" params={{ id: String(r.id) }} className="flex-1 rounded-xl bg-white/5 p-2 hover:bg-white/10">{body}</Link>
              : <div className="flex-1 rounded-xl bg-white/5 p-2">{body}</div>
}

export function DuplicateCard({ receipt, onResolve, busy }: {
  receipt: Receipt; busy?: boolean; onResolve: (resolution: 'same_purchase' | 'bought_twice', candidate?: number) => void
}) {
  const candidates = receipt.duplicate_candidates.length ? receipt.duplicate_candidates : receipt.duplicate_of ? [receipt.duplicate_of] : []
  const [i, setI] = useState(0)
  const other = candidates[Math.min(i, candidates.length - 1)]
  if (!other) return null
  const why = WHY[receipt.duplicate_level ?? ''] ?? WHY.fuzzy
  return (
    <section className="rounded-2xl border border-violet-400/30 bg-violet-500/10 p-3" aria-label="Möglicher Doppelbeleg">
      <div className="mb-2 flex items-center gap-2 text-sm">
        <Icon name="copy" className="size-4 text-violet-300" /><b>Doppelt?</b>
        <span className="text-muted">{why.text}</span><Hint text={why.hint} />
        {candidates.length > 1 && (
          <span className="ml-auto flex items-center gap-1 text-xs text-muted">
            <button className="btn-light !p-1" aria-label="Vorheriger" disabled={i === 0} onClick={() => setI(i - 1)}><Icon name="left" /></button>
            {i + 1}/{candidates.length}
            <button className="btn-light !p-1" aria-label="Nächster" disabled={i >= candidates.length - 1} onClick={() => setI(i + 1)}><Icon name="right" /></button>
          </span>)}
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Side r={receipt} label="Dieser" />
        <Side r={other} label="Schon da" link />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <button className="btn gap-2" disabled={busy} onClick={() => onResolve('same_purchase', other.id)}><Icon name="copy" />Gleicher Einkauf</button>
        <button className="btn-light gap-2" disabled={busy} onClick={() => onResolve('bought_twice')}><Icon name="check" />Nicht doppelt</button>
      </div>
    </section>
  )
}
