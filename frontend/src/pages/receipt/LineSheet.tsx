// Bottom sheet to edit one receipt line on small screens: every field, discounts, product and pack size.
import { useEffect } from 'react'
import type { Item, Receipt, ReceiptJson } from '../../api'
import { Icon } from '../../components/Icon'
import { ProductPicker } from '../../components/ProductPicker'
import { QtyCell } from '../../components/QtyCell'
import { NumCell, TextCell } from './cells'
import { DISCOUNT_KINDS, LINE_TYPES } from './labels'
import type { Issue } from './problems'

type Line = ReceiptJson['lines'][number]
const field = 'flex flex-col gap-1 text-[11px] uppercase tracking-wide text-muted'

export function LineSheet({ line, item, issues, changed, onChange, onDelete, onClose, onShowPhoto, onSaved }: {
  line: Line; item?: Item; issues: Issue[]; changed: boolean; onChange: (patch: Record<string, unknown>) => void
  onDelete: () => void; onClose: () => void; onShowPhoto?: () => void; onSaved?: (r: Receipt) => void
}) {
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', esc)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', esc); document.body.style.overflow = '' }
  }, [onClose])
  const setDisc = (k: number, patch: Record<string, unknown>) =>
    onChange({ discounts: line.discounts.map((x: any, m: number) => (m === k ? { ...x, ...patch } : x)) })
  return (
    <div className="fixed inset-0 z-40 flex items-end bg-black/60 md:items-center md:justify-center" onClick={onClose}>
      <div role="dialog" aria-label="Zeile bearbeiten" onClick={e => e.stopPropagation()}
           className="max-h-[90vh] w-full overflow-y-auto rounded-t-2xl border border-line bg-surface p-4 pb-8 md:max-w-lg md:rounded-2xl md:pb-4">
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-white/20 md:hidden" />
        <div className="mb-3 flex items-center gap-2">
          <h2 className="flex-1 font-semibold">Zeile</h2>
          {onShowPhoto && <button className="btn-light gap-1 text-xs" onClick={onShowPhoto}><Icon name="image" />Im Foto</button>}
          <button className="btn-light !px-2" aria-label="Schließen" onClick={onClose}><Icon name="close" /></button>
        </div>
        {issues.map((x, k) => (
          <p key={k} className={`mb-2 flex items-center gap-2 text-sm ${x.level === 'error' ? 'text-rose-300' : 'text-amber-300'}`}>
            <Icon name="alert" />{x.text}</p>))}
        <div className="space-y-3">
          <label className={field}>Text<TextCell label="Artikeltext" className="!border-line" value={line.raw_text} onChange={v => onChange({ raw_text: v })} /></label>
          <div className="grid grid-cols-3 gap-2">
            <label className={field}>Menge<NumCell label="Menge" className="!border-line" value={line.quantity} onChange={v => onChange({ quantity: v })} placeholder="1" /></label>
            <label className={field}>Einzel<NumCell label="Einzelpreis" money className="!border-line" value={line.unit_price} onChange={v => onChange({ unit_price: v })} /></label>
            <label className={field}>Betrag<NumCell label="Betrag" money className="!border-line font-semibold" value={line.line_total} onChange={v => onChange({ line_total: v })} /></label>
          </div>
          <label className={field}>Art<select className="cell !border-line" aria-label="Typ" value={line.type} onChange={e => onChange({ type: e.target.value })}>
            {LINE_TYPES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>

          {line.type === 'product' && (
            <div className={field}>Produkt
              {!item || changed ? <span className="normal-case tracking-normal text-faint">Wird nach dem Speichern zugeordnet</span>
                : <div className="space-y-2 normal-case tracking-normal"><ProductPicker item={item} />{onSaved && <QtyCell inline item={item} onSaved={onSaved} />}</div>}
            </div>)}

          <div className="space-y-2">
            {line.discounts.map((x: any, k: number) => (
              <div key={k} className="space-y-2 rounded-xl bg-emerald-400/5 p-2">
                <div className="flex items-center gap-2">
                  <TextCell label="Rabatttext" className="!border-line" value={x.raw_text} onChange={v => setDisc(k, { raw_text: v })} />
                  <NumCell label="Rabattbetrag" money className="!w-24 !border-line text-emerald-300" value={x.amount} onChange={v => setDisc(k, { amount: v })} />
                  <button className="btn-light !px-2 text-rose-300" aria-label="Rabatt löschen"
                          onClick={() => onChange({ discounts: line.discounts.filter((_: any, m: number) => m !== k) })}><Icon name="trash" /></button>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <select className="cell !w-auto !border-line" aria-label="Rabattart" value={x.kind} onChange={e => setDisc(k, { kind: e.target.value })}>
                    {DISCOUNT_KINDS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
                  <label className="flex items-center gap-1 text-muted"><input type="checkbox" checked={!!x.already_included} onChange={e => setDisc(k, { already_included: e.target.checked })} />schon im Preis</label>
                </div>
              </div>))}
            <button className="btn-light gap-1 text-xs" onClick={() => onChange({ discounts: [...line.discounts, { raw_text: 'Rabatt', amount: null, percent: null, kind: 'promo', already_included: false, source_rows: [] }] })}>
              <Icon name="plus" />Rabatt</button>
          </div>
        </div>
        <div className="mt-5 flex gap-2">
          <button className="btn-light gap-1 text-rose-300" onClick={onDelete}><Icon name="trash" />Löschen</button>
          <button className="btn ml-auto gap-1 !px-6" onClick={onClose}><Icon name="check" />Fertig</button>
        </div>
      </div>
    </div>
  )
}
