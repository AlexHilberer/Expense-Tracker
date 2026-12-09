// Category tree with products as leaves: browse, create, rename, move and delete products. Nodes sum spend below them.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useMemo, useState } from 'react'
import { api, eur, fmtDate, type Category, type ProductRow } from '../../api'

type Node = { id: string; name: string; isLeaf: boolean; children: Node[]; products: ProductRow[]; spent: number; count: number }
type Form = { kind: 'edit'; id: number } | { kind: 'create'; categoryId: string | null }   // null = pick the category in the form
const NONE = '_none'

function build(categories: Category[], products: ProductRow[], keepEmpty: boolean): Node[] {
  const make = (id: string, name: string, isLeaf: boolean): Node => ({ id, name, isLeaf, children: [], products: [], spent: 0, count: 0 })
  const nodes = new Map<string, Node>(categories.map(c => [c.id, make(c.id, c.name, c.is_leaf)]))
  nodes.set(NONE, make(NONE, 'Ohne Kategorie', false))
  for (const p of products) (nodes.get(p.category_id ?? NONE) ?? nodes.get(NONE)!).products.push(p)
  const roots: Node[] = []
  for (const c of [...categories, { id: NONE, parent_id: null }]) {
    const n = nodes.get(c.id)!, parent = c.parent_id ? nodes.get(c.parent_id) : undefined
    ;(parent ? parent.children : roots).push(n)
  }
  const total = (n: Node): Node | null => {
    n.children = n.children.map(total).filter((c): c is Node => c !== null).sort((a, b) => b.spent - a.spent || a.name.localeCompare(b.name))
    n.products.sort((a, b) => b.spent - a.spent || a.name.localeCompare(b.name))
    n.spent = n.products.reduce((s, p) => s + p.spent, 0) + n.children.reduce((s, c) => s + c.spent, 0)
    n.count = n.products.length + n.children.reduce((s, c) => s + c.count, 0)
    return n.count || (keepEmpty && n.id !== NONE) ? n : null
  }
  return roots.map(total).filter((n): n is Node => n !== null).sort((a, b) => b.spent - a.spent || a.name.localeCompare(b.name))
}

export function ProductTree({ categories, products, allNames, searching }: { categories: Category[]; products: ProductRow[]; allNames: string[]; searching: boolean }) {
  const roots = useMemo(() => build(categories, products, !searching), [categories, products, searching])
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [form, setForm] = useState<Form | null>(null)
  const qc = useQueryClient()
  const remove = useMutation({
    mutationFn: (id: number) => api.deleteProduct(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['products'] }),
  })
  const toggle = (id: string) => setOpen(o => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const reveal = (categoryId: string) => setOpen(o => {
    const n = new Set(o)
    for (let c = categories.find(x => x.id === categoryId); c; c = categories.find(x => x.id === c!.parent_id)) n.add(c.id)
    return n
  })
  const max = Math.max(1, ...roots.map(r => r.spent))
  const editorFor = (f: Form, product?: ProductRow) => (
    <ProductEditor key={f.kind === 'edit' ? f.id : `new-${f.categoryId}`} product={product} categoryId={f.kind === 'create' ? f.categoryId : null}
                   categories={categories} allNames={allNames} onDone={() => setForm(null)} onSaved={reveal} />
  )

  const branch = (n: Node, depth: number) => {
    const isOpen = searching || open.has(n.id)
    return (
      <li key={n.id}>
        <button className="flex w-full items-center gap-2 rounded-lg py-1.5 pr-2 text-left hover:bg-white/5" style={{ paddingLeft: `${depth * 1.25 + 0.5}rem` }}
                aria-expanded={isOpen} onClick={() => toggle(n.id)}>
          <span className={`inline-block w-3 text-lg leading-none text-muted transition-transform ${isOpen ? 'rotate-90' : ''}`}>›</span>
          <span className={`min-w-0 flex-1 truncate ${depth === 0 ? 'font-semibold' : ''} ${n.count ? '' : 'text-muted'}`}>{n.name}</span>
          <span className="text-xs text-faint">{n.count} Produkte</span>
          {depth === 0 && <span className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-white/5 sm:block">
            <span className="block h-full rounded-full bg-gradient-to-r from-blue-500 to-cyan-400" style={{ width: `${(n.spent / max) * 100}%` }} /></span>}
          <span className="w-20 text-right tabular-nums">{eur(n.spent)}</span>
        </button>
        {isOpen && <ul>
          {n.children.map(c => branch(c, depth + 1))}
          {n.products.map(p => (
            <li key={p.id} style={{ paddingLeft: `${(depth + 1) * 1.25 + 1.25}rem` }}>
              {form?.kind === 'edit' && form.id === p.id ? editorFor(form, p) : (
                <div className="flex items-center gap-2 rounded-lg py-1 pr-2 text-sm hover:bg-white/5">
                  <Link to="/products/$id" params={{ id: String(p.id) }} className="min-w-0 flex-1 truncate text-cyan-200 hover:underline">{p.name}</Link>
                  <button className="rounded px-2 py-0.5 text-xs text-muted hover:bg-white/10 hover:text-ink" onClick={() => setForm({ kind: 'edit', id: p.id })}>Bearbeiten</button>
                  {p.purchases === 0 && <button className="rounded px-2 py-0.5 text-xs text-rose-300 hover:bg-rose-400/10" disabled={remove.isPending}
                                                onClick={() => remove.mutate(p.id)}>Löschen</button>}
                  <span className="hidden text-xs text-faint sm:inline">{p.last_bought ? `zuletzt ${fmtDate(p.last_bought)}` : 'noch nicht gekauft'}</span>
                  <span className="w-20 text-right tabular-nums text-muted">{eur(p.spent)}</span>
                </div>)}
            </li>))}
          {n.isLeaf && (
            <li style={{ paddingLeft: `${(depth + 1) * 1.25 + 1.25}rem` }}>
              {form?.kind === 'create' && form.categoryId === n.id ? editorFor(form)
                : <button className="rounded px-2 py-1 text-xs text-cyan-300 hover:bg-white/5" onClick={() => setForm({ kind: 'create', categoryId: n.id })}>+ Produkt hinzufügen</button>}
            </li>)}
        </ul>}
      </li>
    )
  }

  return (
    <div className="card">
      <div className="mb-2 flex flex-wrap items-center justify-end gap-3 text-xs">
        <button className="btn !py-1.5 !text-sm mr-auto" onClick={() => setForm({ kind: 'create', categoryId: null })}>+ Neues Produkt</button>
        <button className="link" onClick={() => setOpen(new Set([...categories.map(c => c.id), NONE]))}>alle aufklappen</button>
        <button className="link" onClick={() => setOpen(new Set())}>alle zuklappen</button>
      </div>
      {form?.kind === 'create' && form.categoryId === null && editorFor(form)}
      {roots.length ? <ul>{roots.map(r => branch(r, 0))}</ul> : <p className="text-sm text-muted">Keine Produkte gefunden.</p>}
      {remove.isError && <p className="mt-2 text-xs text-rose-300">{String(remove.error)}</p>}
    </div>
  )
}

// Create a product or edit one (rename / move). A name that already exists merges the two.
function ProductEditor({ product, categoryId, categories, allNames, onDone, onSaved }: {
  product?: ProductRow; categoryId: string | null; categories: Category[]; allNames: string[]; onDone: () => void; onSaved: (categoryId: string) => void
}) {
  const [name, setName] = useState(product?.name ?? '')
  const [cat, setCat] = useState(product?.category_id ?? categoryId ?? '')
  const qc = useQueryClient()
  const save = useMutation({
    mutationFn: (): Promise<{ category_id: string | null }> => product ? api.editProduct(product.id, { name: name.trim(), category_id: cat || undefined }) : api.createProduct(name.trim(), cat),
    onSuccess: res => {
      void qc.invalidateQueries({ queryKey: ['products'] }); void qc.invalidateQueries({ queryKey: ['product'] })
      if (res.category_id) onSaved(res.category_id)
      onDone()
    },
  })
  const options = useMemo(() => categories.filter(c => c.is_leaf).sort((a, b) => a.path.localeCompare(b.path)), [categories])
  const mergesInto = product && name.trim().toLowerCase() !== product.name.toLowerCase() && allNames.some(n => n.toLowerCase() === name.trim().toLowerCase())
  return (
    <form className="my-1 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-white/5 p-2 text-sm"
          onSubmit={e => { e.preventDefault(); if (name.trim() && cat) save.mutate() }}>
      <input className="input min-w-0 flex-1" aria-label="Produktname" placeholder="Produktname" list="product-names" value={name} autoFocus
             onChange={e => setName(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') onDone() }} />
      <select className="input max-w-full" aria-label="Kategorie" value={cat} onChange={e => setCat(e.target.value)}>
        {!cat && <option value="">– Kategorie wählen –</option>}
        {options.map(c => <option key={c.id} value={c.id}>{c.path}</option>)}
      </select>
      <button className="btn" disabled={!name.trim() || !cat || save.isPending}>{product ? (mergesInto ? 'Zusammenführen' : 'Speichern') : 'Anlegen'}</button>
      <button type="button" className="btn-light" onClick={onDone}>Abbrechen</button>
      {product && <p className="w-full text-xs text-muted">{mergesInto ? 'Dieses Produkt gibt es schon – alle Käufe wandern dorthin.' : 'Name eines anderen Produkts eingeben, um beide zusammenzuführen.'}</p>}
      <datalist id="product-names">{allNames.map(n => <option key={n} value={n} />)}</datalist>
      {save.isError && <p className="w-full text-xs text-rose-300">{String(save.error)}</p>}
    </form>
  )
}
