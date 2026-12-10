// Small screens: receipt lines as compact cards; tapping one opens the edit sheet.
import { eur, type Item, type Receipt, type ReceiptJson } from '../../api'
import { Icon } from '../../components/Icon'
import { NumCell, TextCell } from './cells'
import { ADJUSTMENT_KINDS, LINE_TYPES } from './labels'
import type { Issue } from './problems'

type Props = {
  draft: ReceiptJson; setDraft: (f: (d: ReceiptJson) => ReceiptJson) => void; items: (Item | undefined)[]
  issues: Map<number, Issue[]>; selected: number | null; onOpen: (i: number) => void; onSaved?: (r: Receipt) => void
}

const TYPE = Object.fromEntries(LINE_TYPES)

export function LineCards({ draft, setDraft, items, issues, selected, onOpen }: Props) {
  const setAdj = (i: number, patch: Record<string, unknown>) => setDraft(d => ({ ...d, receipt_adjustments: d.receipt_adjustments.map((a, j) => (j === i ? { ...a, ...patch } : a)) }))
  return (
    <ul className="space-y-1.5">
      {draft.lines.map((l, i) => {
        const iss = issues.get(i) ?? []
        const level = iss.some(x => x.level === 'error') ? 'error' : iss.length ? 'warn' : null
        const item = items[i]
        const disc = l.discounts.filter((x: any) => !x.already_included).reduce((s: number, x: any) => s + (x.amount ?? 0), 0)
        const changed = item && item.raw_text !== l.raw_text
        return (
          <li key={i}>
            <button onClick={() => onOpen(i)} data-line={i}
                    className={`flex w-full gap-3 rounded-xl border px-3 py-2.5 text-left ${selected === i ? 'border-cyan-400/50 bg-cyan-400/10'
                      : level === 'error' ? 'border-rose-400/40 bg-rose-500/[.07]' : level === 'warn' ? 'border-amber-400/40 bg-amber-400/[.06]' : 'border-line bg-white/[.02]'}`}>
              <div className="min-w-0 flex-1">
                <div className="break-words text-sm">{l.raw_text || <span className="text-faint">Neue Zeile</span>}</div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                  {l.type !== 'product' ? <span className="badge bg-white/5">{TYPE[l.type] ?? l.type}</span>
                    : item?.product && !changed ? <span className={`badge ${item.needs_review ? 'bg-amber-400/15 text-amber-200' : 'bg-violet-400/15 text-violet-200'}`}>
                        <Icon name="tag" className="size-3" />{item.product.name}{item.needs_review && ' ?'}</span>
                    : <span className="badge bg-white/5 text-faint"><Icon name="tag" className="size-3" />neu</span>}
                  {l.quantity && l.quantity !== 1 && <span className="tabular-nums">{l.quantity.toLocaleString('de-DE')} {l.unit && l.unit !== 'pcs' ? l.unit : '×'}{l.unit_price ? ` · ${eur(l.unit_price)}` : ''}</span>}
                  {iss.map((x, k) => <span key={k} className={`flex items-center gap-1 ${x.level === 'error' ? 'text-rose-300' : 'text-amber-300'}`}><Icon name="alert" className="size-3" />{x.text}</span>)}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div className="font-medium tabular-nums">{eur(l.line_total)}</div>
                {disc !== 0 && <div className="text-xs tabular-nums text-emerald-300">{eur(disc)}</div>}
              </div>
            </button>
          </li>
        )
      })}
      {draft.receipt_adjustments.map((a, i) => (
        <li key={`a${i}`} className="flex items-center gap-2 rounded-xl border border-violet-400/30 bg-violet-500/5 px-3 py-2">
          <div className="min-w-0 flex-1 space-y-1">
            <TextCell label="Bon-Rabatt" value={a.raw_text} onChange={v => setAdj(i, { raw_text: v })} />
            <select className="cell !w-auto text-xs" aria-label="Art" value={a.kind} onChange={e => setAdj(i, { kind: e.target.value })}>
              {ADJUSTMENT_KINDS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
          </div>
          <NumCell label="Bon-Rabattbetrag" money className="!w-24 text-violet-200" value={a.amount} onChange={v => setAdj(i, { amount: v })} />
          <button className="btn-light !px-2 text-rose-300" aria-label="Bon-Rabatt löschen"
                  onClick={() => setDraft(d => ({ ...d, receipt_adjustments: d.receipt_adjustments.filter((_, j) => j !== i) }))}><Icon name="trash" /></button>
        </li>))}
    </ul>
  )
}
