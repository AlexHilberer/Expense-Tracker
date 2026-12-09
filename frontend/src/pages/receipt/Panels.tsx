import type { ReceiptJson } from '../../api'
import { MARK_COLOR, type RowMark } from '../../components/ReceiptImage'
import { TextCell } from './cells'
import type { Problem } from './problems'

export function HeaderFields({ draft, set }: { draft: ReceiptJson; set: (k: string, v: unknown) => void }) {
  const field = 'flex flex-col gap-0.5 text-[11px] uppercase tracking-wide text-muted'
  return (
    <div className="grid grid-cols-2 md:grid-cols-[2fr_2fr_1.2fr_1fr] gap-x-3 gap-y-2">
      <label className={field}>Markt<TextCell label="Markt" className="!border-line" value={draft.store_chain} onChange={v => set('store_chain', v)} /></label>
      <label className={field}>Adresse<TextCell label="Adresse" className="!border-line" value={draft.store_address} onChange={v => set('store_address', v || null)} /></label>
      <label className={field}>Datum<input type="date" aria-label="Datum" className={`cell !border-line ${draft.date ? '' : '!border-rose-400/70'}`} value={draft.date ?? ''} onChange={e => set('date', e.target.value || null)} /></label>
      <label className={field}>Summe<input aria-label="Summe" inputMode="decimal" className="cell !border-line text-right font-semibold" value={draft.total ?? ''}
        onChange={e => { const t = e.target.value.replace(',', '.'); set('total', t === '' ? null : Number.isNaN(Number(t)) ? draft.total : Number(t)) }} /></label>
    </div>
  )
}

const LEVEL: Record<Problem['level'], RowMark> = { error: 'error', warn: 'warn', uncovered: 'uncovered' }

export function ProblemList({ problems, active, onPick, onAdopt }: {
  problems: Problem[]; active: string | null; onPick: (p: Problem) => void; onAdopt: (row: string) => void
}) {
  if (!problems.length) return <p className="text-sm text-emerald-300">✓ Keine Auffälligkeiten – alle Prüfungen bestanden.</p>
  const n = (l: Problem['level']) => problems.filter(p => p.level === l).length
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-3 text-xs text-muted">
        {n('error') > 0 && <span><b className="text-rose-300">{n('error')}</b> Probleme</span>}
        {n('warn') > 0 && <span><b className="text-amber-300">{n('warn')}</b> unsicher</span>}
        {n('uncovered') > 0 && <span><b className="text-violet-300">{n('uncovered')}</b> Bonzeilen nicht erfasst</span>}
      </div>
      <ul className="max-h-40 space-y-1 overflow-y-auto pr-1">
        {problems.map(p => (
          <li key={p.key} className={`flex items-center gap-2 rounded-lg px-2 py-1 text-sm ${active === p.key ? 'bg-white/10' : 'hover:bg-white/5'}`}>
            <span className="size-2 shrink-0 rounded-full" style={{ background: MARK_COLOR[LEVEL[p.level]] }} />
            <button className="min-w-0 flex-1 truncate text-left" onClick={() => onPick(p)} title={p.text}>
              {p.level === 'uncovered' ? <><span className="text-violet-300">Nicht erfasst:</span> <span className="font-mono text-xs">{p.text}</span></> : p.text}
            </button>
            {p.level === 'uncovered' && p.row && <button className="btn-light !px-2 !py-0.5 text-xs" onClick={() => onAdopt(p.row!)}>Als Zeile übernehmen</button>}
          </li>))}
      </ul>
    </div>
  )
}
