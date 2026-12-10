// Pick what the price history shows: a whole category (e.g. all red wines) or single products, walking the tree.
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api'
import { Icon } from '../../components/Icon'

export function ProductSelect({ category, products, onChange }: {
  category?: string; products: number[]; onChange: (category: string | undefined, products: number[]) => void
}) {
  const [open, setOpen] = useState(false)
  const [at, setAt] = useState<string | undefined>(category)
  const [query, setQuery] = useState('')
  const q = query.trim()
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories, staleTime: 60000 })
  const byId = new Map((cats.data ?? []).map(c => [c.id, c]))
  const here = at ? byId.get(at) : undefined
  const list = useQuery({ queryKey: ['products', 'select', q, at], enabled: open && (!!q || !!at),
                          queryFn: () => (q ? api.products(q, 40) : api.products(undefined, 200, at)) })
  const chosen = useQuery({ queryKey: ['products', 'chosen', products], enabled: products.length > 0,
                            queryFn: () => Promise.all(products.map(api.product)) })
  const subs = (cats.data ?? []).filter(c => c.parent_id === (at ?? null)).sort((a, b) => a.name.localeCompare(b.name, 'de'))
  const toggle = (id: number) => onChange(at ?? category, products.includes(id) ? products.filter(p => p !== id) : [...products, id])
  const label = products.length ? `${products.length} ${products.length === 1 ? 'Produkt' : 'Produkte'}`
    : category ? `Alle in ${byId.get(category)?.name ?? category}` : 'Produkte wählen'

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-light" aria-expanded={open} onClick={() => { setAt(category); setOpen(o => !o) }}>
          <Icon name="filter" />{label}<Icon name={open ? 'expand' : 'right'} />
        </button>
        {(chosen.data ?? []).filter(p => products.includes(p.id)).map(p => (
          <span key={p.id} className="badge flex items-center gap-1 bg-white/5 text-ink">
            <span className="break-words">{p.name}</span>
            <button className="text-faint hover:text-ink" aria-label={`${p.name} entfernen`} onClick={() => toggle(p.id)}><Icon name="close" className="size-3" /></button>
          </span>))}
      </div>
      {open && (
        <div className="rounded-xl border border-line bg-surface-2 p-2 text-sm" role="group" aria-label="Produkte wählen">
          <div className="flex items-center gap-1">
            {here && !q && <button className="btn-light !px-2" aria-label="Zurück" onClick={() => setAt(here.parent_id ?? undefined)}><Icon name="left" /></button>}
            <span className="min-w-0 flex-1 break-words px-1 font-medium">{q ? 'Suche' : here?.path ?? 'Kategorien'}</span>
          </div>
          <input className="input mt-2 w-full" placeholder="Produkt suchen" aria-label="Produkt suchen" value={query} onChange={e => setQuery(e.target.value)} />
          <ul className="mt-1 max-h-80 overflow-y-auto">
            {here && !q && (
              <li><button className={`flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left font-medium hover:bg-white/5 ${category === here.id && !products.length ? 'text-violet-300' : 'text-cyan-300'}`}
                          onClick={() => { onChange(here.id, []); setOpen(false) }}>
                <span className="min-w-0 flex-1 break-words">Alle in {here.name}</span>
                {category === here.id && !products.length && <Icon name="check" className="shrink-0" />}
              </button></li>)}
            {!q && subs.map(c => (
              <li key={c.id}><button className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left hover:bg-white/5" onClick={() => setAt(c.id)}>
                <span className="min-w-0 flex-1 break-words">{c.name}</span><Icon name="right" className="shrink-0 text-faint" />
              </button></li>))}
            {(q || at) && (list.data ?? []).filter(p => p.purchases > 0).map(p => (
              <li key={p.id}><label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-2 hover:bg-white/5">
                <input type="checkbox" className="size-4 shrink-0 accent-violet-500" checked={products.includes(p.id)} onChange={() => toggle(p.id)} />
                <span className="min-w-0 flex-1 break-words">{p.name}</span>
                <span className="shrink-0 text-xs text-faint">{p.purchases}×</span>
              </label></li>))}
            {q && list.data && !list.data.some(p => p.purchases > 0) && <li className="px-2 py-2 text-faint">Nichts gefunden</li>}
          </ul>
        </div>)}
    </div>
  )
}
