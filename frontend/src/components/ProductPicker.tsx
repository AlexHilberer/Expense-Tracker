import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Item } from '../api'
import { openAssistant } from './Assistant'
import { CategoryPicker } from './CategoryPicker'
import { Icon } from './Icon'

// Assign a generic product + category to a receipt line. Saved as a user alias (confidence 1.0).
// Keyed by the saved product, so a change from elsewhere (assistant, refetch) resets the form.
export function ProductPicker({ item, onDone }: { item: Item; onDone?: () => void }) {
  return <Picker key={`${item.product?.id}:${item.product?.name}:${item.product?.category_id}`} item={item} onDone={onDone} />
}

function Picker({ item, onDone }: { item: Item; onDone?: () => void }) {
  const qc = useQueryClient()
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories })
  const products = useQuery({ queryKey: ['products', ''], queryFn: () => api.products() })
  const [name, setName] = useState(item.product?.name ?? '')
  const [cat, setCat] = useState(item.product?.category_id ?? '')
  const [busy, setBusy] = useState(false)
  const pick = (n: string) => { setName(n); const p = products.data?.find(x => x.name === n); if (p?.category_id) setCat(p.category_id) }
  const save = async () => {
    setBusy(true)
    try { await api.setProduct(item.id, name.trim(), cat || null); await qc.invalidateQueries(); onDone?.() } finally { setBusy(false) }
  }
  return (
    <div className="flex flex-wrap gap-1.5 items-center" onClick={e => e.stopPropagation()}>
      <input className="input w-48" list="product-names" value={name} placeholder="Produkt (allgemein)" onChange={e => pick(e.target.value)} />
      <datalist id="product-names">{products.data?.map(p => <option key={p.id} value={p.name} />)}</datalist>
      <div className="w-full sm:w-72"><CategoryPicker categories={cats.data ?? []} value={cat} onChange={setCat} /></div>
      <button className="btn" disabled={!name.trim() || busy} onClick={save}>Speichern</button>
      {onDone && <button className="btn-light" onClick={onDone}>Abbrechen</button>}
      <button type="button" className="btn-light gap-1" onClick={() => openAssistant({ item_id: item.id }, `Zeile: ${item.raw_text}`)}>
        <Icon name="sparkles" className="text-violet-300" />Assistent</button>
    </div>
  )
}
