import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Item } from '../api'
import { openAssistant } from './Assistant'
import { CategoryPicker } from './CategoryPicker'
import { Hint } from './Hint'
import { Icon } from './Icon'
import { toast, toastError } from './Toast'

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
  const [remember, setRemember] = useState(false)
  const store = item.remember_store
  const renamed = !!item.product && name.trim().toLowerCase() !== item.product.name.toLowerCase()
  const pick = (n: string) => { setName(n); const p = products.data?.find(x => x.name === n); if (p?.category_id) setCat(p.category_id) }
  const save = async () => {
    setBusy(true)
    try { await api.setProduct(item.id, name.trim(), cat || null, remember && renamed); await qc.invalidateQueries(); onDone?.() }
    catch (e) { toastError(e) } finally { setBusy(false) }
  }
  const confirmAtStore = () => void api.rememberItem(item.id).then(() => {
    toast(`Gemerkt für ${store}`, { kind: 'ok' }); void qc.invalidateQueries()
  }, toastError)
  return (
    <div className="flex flex-wrap gap-1.5 items-center" onClick={e => e.stopPropagation()}>
      {item.match_source === 'alias_check' && (
        <div className="flex w-full flex-wrap items-center gap-2 rounded-lg bg-amber-400/10 px-2.5 py-2 text-sm text-amber-200">
          <Icon name="alert" className="text-amber-300" />
          <span className="min-w-0 flex-1">Stimmt dieses Produkt?</span>
          {store && <button type="button" className="btn-light w-full justify-center gap-1 sm:w-auto" onClick={confirmAtStore}>
            <Icon name="check" />Stimmt · bei {store} merken</button>}
        </div>)}
      <input className="input w-48" list="product-names" value={name} placeholder="Produkt (allgemein)" onChange={e => pick(e.target.value)} />
      <datalist id="product-names">{products.data?.map(p => <option key={p.id} value={p.name} />)}</datalist>
      <div className="w-full sm:w-72"><CategoryPicker categories={cats.data ?? []} value={cat} onChange={setCat} /></div>
      {renamed && store && (
        <label className="flex w-full items-center gap-2 text-sm text-muted">
          <input type="checkbox" className="size-4 accent-violet-500" checked={remember} onChange={e => setRemember(e.target.checked)} />
          Bei {store} merken
          <Hint text={`Bei starker Umbenennung fragt die App sonst bei jedem neuen Bon nach. Gilt nur für ${store}.`} />
        </label>)}
      <button className="btn" disabled={!name.trim() || busy} onClick={save}>Speichern</button>
      {onDone && <button className="btn-light" onClick={onDone}>Abbrechen</button>}
      <button type="button" className="btn-light gap-1" onClick={() => openAssistant({ item_id: item.id }, `Zeile: ${item.raw_text}`, item.remember_store)}>
        <Icon name="sparkles" className="text-violet-300" />Assistent</button>
    </div>
  )
}
