// Quantity of a receipt line: '2 × 250 g', '0.503 kg' and the price per kg / l / piece. Click to fix the pack size.
import { useState } from 'react'
import { api, eur, fmtAmount, perUnit, type Item, type Receipt } from '../api'

const SOURCE: Record<string, string> = { text: 'Größe vom Beleg', llm: 'Größe von der KI gelesen', user: 'Größe von dir gesetzt' }

function parse(input: string): { size: number; unit: string } | null {
  const m = input.trim().replace(',', '.').match(/^(\d+(?:\.\d+)?)\s*(g|kg|ml|l|pcs|st|stk)?$/i)
  if (!m) return null
  const unit = (m[2] ?? 'pcs').toLowerCase()
  return { size: Number(m[1]), unit: unit === 'st' || unit === 'stk' ? 'pcs' : unit }
}

export function QtyCell({ item, onSaved, inline = false }: { item: Item; onSaved: (r: Receipt) => void; inline?: boolean }) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(item.pack_size ? fmtAmount(item.pack_size, item.pack_unit) : '')
  const [error, setError] = useState('')
  if (item.type !== 'product') return item.count && item.count !== 1 ? <>{item.count} ×</> : null

  const save = async (clear = false) => {
    const p = clear ? null : parse(value)
    if (!clear && !p) { setError('z. B. 500 g, 1 l, 6 Stk'); return }
    onSaved(await api.setPack(item.id, p?.size ?? null, p?.unit ?? null))
    setEditing(false)
  }
  if (editing) return (
    <div className="flex gap-1 justify-end items-center" onClick={e => e.stopPropagation()}>
      <input className="input w-24" autoFocus placeholder="500 g" value={value} onChange={e => { setValue(e.target.value); setError('') }}
             onKeyDown={e => e.key === 'Enter' && void save()} />
      <button className="btn" onClick={() => void save()}>OK</button>
      {item.pack_source === 'user' && <button className="btn-light" title="Größe vom Beleg verwenden" onClick={() => void save(true)}>zurücksetzen</button>}
      {error && <span className="text-xs text-rose-300">{error}</span>}
    </div>
  )
  const weighed = !item.pack_size && item.amount_unit !== 'pcs'
  const count = item.count && item.count !== 1 ? `${+item.count.toFixed(3)} × ` : ''
  const label = weighed ? fmtAmount(item.amount, item.amount_unit)
    : item.pack_size ? count + fmtAmount(item.pack_size, item.pack_unit) : count
  const showPrice = item.unit_price_normalized !== null && (item.amount_unit !== 'pcs' || (item.count ?? 1) > 1)
  return (
    <button className={inline ? 'text-left text-xs text-muted hover:text-ink' : 'text-right w-full'} title={item.pack_source ? SOURCE[item.pack_source] : 'antippen, um die Packungsgröße zu setzen'}
            onClick={e => { e.stopPropagation(); setEditing(true) }}>
      {label || <span className="text-faint">+ Größe</span>}{item.pack_source === 'llm' && <sup className="text-faint">~</sup>}
      {showPrice && (inline ? <span> · {eur(item.unit_price_normalized)}{perUnit(item.amount_unit).slice(1)}</span>
                            : <div className="text-xs text-muted">{eur(item.unit_price_normalized)}{perUnit(item.amount_unit).slice(1)}</div>)}
    </button>
  )
}
