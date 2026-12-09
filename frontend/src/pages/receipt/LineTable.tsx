// Editable receipt lines: every cell is an input; problems are tinted and explained; focus links to the photo.
import { Fragment, useEffect, useRef, useState } from 'react'
import type { Item, Receipt, ReceiptJson } from '../../api'
import { ProductPicker } from '../../components/ProductPicker'
import { QtyCell } from '../../components/QtyCell'
import { NumCell, TextCell } from './cells'
import type { Issue } from './problems'

const TYPES: [string, string][] = [['product', 'Artikel'], ['deposit', 'Pfand'], ['deposit_return', 'Pfand zurück'], ['fee', 'Gebühr'], ['other', 'Sonstiges']]
const KINDS: [string, string][] = [['markdown_sticker', 'Reduziert'], ['promo', 'Aktion'], ['app_coupon', 'App-Coupon'], ['store_coupon', 'Coupon'], ['free_item', 'Gratis'], ['other', 'Sonstiges']]
const ADJ_KINDS: [string, string][] = [['store_coupon', 'Coupon'], ['partner_coupon', 'Partner-Coupon'], ['app_coupon', 'App-Coupon'], ['promo', 'Aktion'], ['other', 'Sonstiges']]

type Props = {
  draft: ReceiptJson; setDraft: (f: (d: ReceiptJson) => ReceiptJson) => void; items: (Item | undefined)[]
  issues: Map<number, Issue[]>; selected: number | null; onSelect: (i: number | null) => void; onSaved?: (r: Receipt) => void
}

export function LineTable({ draft, setDraft, items, issues, selected, onSelect, onSaved }: Props) {
  const [picking, setPicking] = useState<number | null>(null)
  const body = useRef<HTMLTableSectionElement>(null)
  useEffect(() => {
    if (selected === null) return
    const tr = body.current?.querySelector<HTMLElement>(`[data-line="${selected}"]`)
    if (tr && !tr.contains(document.activeElement)) tr.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected])
  const setLine = (i: number, patch: Record<string, unknown>) => setDraft(d => ({ ...d, lines: d.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }))
  const setDisc = (i: number, k: number, patch: Record<string, unknown>) =>
    setLine(i, { discounts: draft.lines[i].discounts.map((x: any, m: number) => (m === k ? { ...x, ...patch } : x)) })
  const setAdj = (i: number, patch: Record<string, unknown>) => setDraft(d => ({ ...d, receipt_adjustments: d.receipt_adjustments.map((a, j) => (j === i ? { ...a, ...patch } : a)) }))

  return (
    <div className="overflow-x-auto -mx-1">
      <table className="tbl min-w-[740px] table-fixed">
        <thead><tr>
          <th className="w-3" /><th className="w-[23%]">Artikel (wie gedruckt)</th><th className="w-[6.25rem]">Typ</th><th className="w-14 text-right">Menge</th>
          <th className="w-[4.5rem] text-right">Einzel</th><th className="w-[4.75rem] text-right">Betrag</th><th>Produkt · Packung</th><th className="w-14" />
        </tr></thead>
        <tbody ref={body}>
          {draft.lines.map((l, i) => {
            const iss = issues.get(i) ?? []
            const level = iss.some(x => x.level === 'error') ? 'error' : iss.length ? 'warn' : null
            const item = items[i]
            const changed = item && item.raw_text !== l.raw_text
            const tint = level === 'error' ? 'bg-rose-500/[.07]' : level === 'warn' ? 'bg-amber-400/[.06]' : ''
            return (
              <Fragment key={i}>
                <tr data-line={i} onFocusCapture={() => onSelect(i)} onClick={() => onSelect(i)}
                    className={`${tint} ${selected === i ? '!bg-cyan-400/10' : ''}`}>
                  <td className="!px-0"><div title={iss.map(x => x.text).join('\n')}
                    className={`h-8 w-1 rounded-full ${level === 'error' ? 'bg-up' : level === 'warn' ? 'bg-amber-400' : selected === i ? 'bg-cyan-400' : 'bg-transparent'}`} /></td>
                  <td>
                    <TextCell label="Artikeltext" value={l.raw_text} onChange={v => setLine(i, { raw_text: v })} placeholder="Artikeltext" />
                    {iss.map((x, k) => <div key={k} className={`px-1.5 text-[11px] ${x.level === 'error' ? 'text-rose-300' : 'text-amber-300'}`}>{x.text}</div>)}
                  </td>
                  <td><select className="cell" aria-label="Typ" value={l.type} onChange={e => setLine(i, { type: e.target.value })}>
                    {TYPES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></td>
                  <td><NumCell label="Menge" value={l.quantity} onChange={v => setLine(i, { quantity: v })} placeholder="1" /></td>
                  <td><NumCell label="Einzelpreis" money value={l.unit_price} onChange={v => setLine(i, { unit_price: v })} /></td>
                  <td><NumCell label="Betrag" money className="font-medium" value={l.line_total} onChange={v => setLine(i, { line_total: v })} /></td>
                  <td className="text-xs">
                    {l.type !== 'product' ? <span className="text-faint">–</span>
                      : !item || changed ? <span className="text-faint">wird nach dem Speichern zugeordnet</span>
                      : picking === i ? <ProductPicker item={item} onDone={() => setPicking(null)} />
                      : <div className="min-w-0">
                          <button className="block w-full min-w-0 text-left" onClick={() => setPicking(i)} title={`${item.product?.category_path ?? ''} – Produkt ändern`}>
                            <div className="truncate text-sm">{item.product?.name ?? <span className="text-faint">nicht zugeordnet</span>}</div>
                            <div className="truncate text-muted">{item.product?.category_path?.split(' › ').slice(-1)[0]}</div>
                          </button>
                          {onSaved && <div className="mt-0.5"><QtyCell inline item={item} onSaved={onSaved} /></div>}
                        </div>}
                  </td>
                  <td className="whitespace-nowrap text-right">
                    <button className="px-0.5 text-xs link" title="Rabatt hinzufügen" onClick={() => setLine(i, { discounts: [...l.discounts, { raw_text: 'Rabatt', amount: null, percent: null, kind: 'promo', already_included: false, source_rows: [] }] })}>+ %</button>
                    <button className="px-1 text-rose-300" title="Zeile löschen" aria-label="Zeile löschen" onClick={() => { setDraft(d => ({ ...d, lines: d.lines.filter((_, j) => j !== i) })); onSelect(null) }}>✕</button>
                  </td>
                </tr>
                {l.discounts.map((x: any, k: number) => (
                  <tr key={`${i}-${k}`} className={`text-emerald-300 ${selected === i ? 'bg-cyan-400/5' : ''}`} onFocusCapture={() => onSelect(i)}>
                    <td /><td className="pl-4"><div className="flex items-center gap-1"><span className="text-faint">↳</span><TextCell label="Rabatttext" value={x.raw_text} onChange={v => setDisc(i, k, { raw_text: v })} /></div></td>
                    <td><select className="cell" aria-label="Rabattart" value={x.kind} onChange={e => setDisc(i, k, { kind: e.target.value })}>{KINDS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></td>
                    <td colSpan={2}><label className="flex items-center gap-1 text-[11px] text-muted"><input type="checkbox" checked={!!x.already_included} onChange={e => setDisc(i, k, { already_included: e.target.checked })} /> schon im Preis</label></td>
                    <td><NumCell label="Rabattbetrag" money value={x.amount} onChange={v => setDisc(i, k, { amount: v })} /></td>
                    <td />
                    <td className="text-right"><button className="px-1 text-rose-300" aria-label="Rabatt löschen" onClick={() => setLine(i, { discounts: l.discounts.filter((_: any, m: number) => m !== k) })}>✕</button></td>
                  </tr>))}
              </Fragment>
            )
          })}
          {draft.receipt_adjustments.map((a, i) => (
            <tr key={`a${i}`} className="text-violet-300">
              <td /><td><TextCell label="Bon-Rabatt" value={a.raw_text} onChange={v => setAdj(i, { raw_text: v })} /><div className="px-1.5 text-[11px] text-faint">auf den ganzen Bon</div></td>
              <td><select className="cell" aria-label="Art" value={a.kind} onChange={e => setAdj(i, { kind: e.target.value })}>{ADJ_KINDS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></td>
              <td /><td /><td><NumCell label="Bon-Rabattbetrag" money value={a.amount} onChange={v => setAdj(i, { amount: v })} /></td><td />
              <td className="text-right"><button className="px-1 text-rose-300" aria-label="Bon-Rabatt löschen" onClick={() => setDraft(d => ({ ...d, receipt_adjustments: d.receipt_adjustments.filter((_, j) => j !== i) }))}>✕</button></td>
            </tr>))}
        </tbody>
      </table>
    </div>
  )
}
