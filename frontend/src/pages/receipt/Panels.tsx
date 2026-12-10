import type { ReceiptJson } from '../../api'
import { Icon } from '../../components/Icon'
import { TextCell } from './cells'
import type { Problem } from './problems'

export function HeaderFields({ draft, set }: { draft: ReceiptJson; set: (k: string, v: unknown) => void }) {
  const field = 'flex flex-col gap-0.5 text-[11px] uppercase tracking-wide text-muted'
  return (
    <div className="grid grid-cols-2 gap-x-3 gap-y-2 md:grid-cols-[2fr_2fr_1.2fr_1fr]">
      <label className={field}>Name auf Bon<TextCell label="Name auf Bon" className="!border-line" value={draft.store_chain} onChange={v => set('store_chain', v)} /></label>
      <label className={field}>Adresse<TextCell label="Adresse" className="!border-line" value={draft.store_address} onChange={v => set('store_address', v || null)} /></label>
      <label className={field}>Datum<input type="date" aria-label="Datum" className={`cell !border-line ${draft.date ? '' : '!border-rose-400/70'}`} value={draft.date ?? ''} onChange={e => set('date', e.target.value || null)} /></label>
      <label className={field}>Summe<input aria-label="Summe" inputMode="decimal" className="cell !border-line text-right font-semibold" value={draft.total ?? ''}
        onChange={e => { const t = e.target.value.replace(',', '.'); set('total', t === '' ? null : Number.isNaN(Number(t)) ? draft.total : Number(t)) }} /></label>
    </div>
  )
}

const LOOK: Record<Problem['level'], { icon: 'alert' | 'tag' | 'plus'; cls: string }> = {
  error: { icon: 'alert', cls: 'text-rose-300' }, warn: { icon: 'tag', cls: 'text-amber-300' }, uncovered: { icon: 'plus', cls: 'text-violet-300' },
}

export function ProblemList({ problems, active, onPick, onAdopt }: {
  problems: Problem[]; active: string | null; onPick: (p: Problem) => void; onAdopt: (row: string) => void
}) {
  if (!problems.length) return <p className="flex items-center gap-2 text-sm text-emerald-300"><Icon name="check" />Alles in Ordnung</p>
  return (
    <ul className="max-h-48 space-y-1 overflow-y-auto pr-1">
      {problems.map(p => (
        <li key={p.key} className={`flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm ${active === p.key ? 'bg-white/10' : 'hover:bg-white/5'}`}>
          <Icon name={LOOK[p.level].icon} className={`size-4 ${LOOK[p.level].cls}`} />
          <button className="min-w-0 flex-1 break-words text-left" onClick={() => onPick(p)}>
            {p.level === 'uncovered' ? <><span className="text-violet-300">Fehlt: </span><span className="font-mono text-xs">{p.text}</span></> : p.text}
          </button>
          {p.level === 'uncovered' && p.row && <button className="btn-light gap-1 !px-2 !py-1 text-xs" onClick={() => onAdopt(p.row!)}><Icon name="plus" />Übernehmen</button>}
        </li>))}
    </ul>
  )
}
