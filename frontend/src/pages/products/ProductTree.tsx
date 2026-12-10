// Category tree with products as leaves: browse, create, rename, move and delete products and app-made categories.
// Nodes sum spend below them.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useMemo, useState } from 'react'
import { api, eur, fmtDate, type Category, type ProductRow } from '../../api'
import { Hint } from '../../components/Hint'
import { Icon } from '../../components/Icon'
import { openAssistant } from '../../components/Assistant'
import { CategoryPicker } from '../../components/CategoryPicker'
import { Menu } from '../../components/Menu'
import { toast, toastError } from '../../components/Toast'

// Indentation shrinks on narrow screens so deep names keep their room.
const indent = (depth: number, extra: number) => `calc(${depth} * clamp(0.5rem, 2.5vw, 1.25rem) + ${extra}rem)`

type Node = { id: string; name: string; isLeaf: boolean; cat?: Category; children: Node[]; products: ProductRow[]; spent: number; count: number }
type Form = { kind: 'edit'; id: number } | { kind: 'create'; categoryId: string | null }   // null = pick the category in the form
type CatForm = { kind: 'sub' | 'rename'; id: string }
const NONE = '_none'

function build(categories: Category[], products: ProductRow[], keepEmpty: boolean): Node[] {
  const make = (id: string, name: string, isLeaf: boolean, cat?: Category): Node => ({ id, name, isLeaf, cat, children: [], products: [], spent: 0, count: 0 })
  const nodes = new Map<string, Node>(categories.map(c => [c.id, make(c.id, c.name, c.is_leaf, c)]))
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
  const [catForm, setCatForm] = useState<CatForm | null>(null)
  const qc = useQueryClient()
  const catChange = (p: Promise<unknown>, done: string) => void p.then(() => {
    toast(done, { kind: 'ok' }); setCatForm(null); void qc.invalidateQueries({ queryKey: ['categories'] })
  }, toastError)
  const remove = useMutation({
    mutationFn: (id: number) => api.deleteProduct(id),
    onSuccess: () => { toast('Gelöscht', { kind: 'ok' }); void qc.invalidateQueries({ queryKey: ['products'] }) },
    onError: toastError,
  })
  const toggle = (id: string) => setOpen(o => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const reveal = (categoryId: string) => setOpen(o => {
    const n = new Set(o)
    for (let c = categories.find(x => x.id === categoryId); c; c = categories.find(x => x.id === c!.parent_id)) n.add(c.id)
    return n
  })
  const max = Math.max(1, ...roots.map(r => r.spent))
  const allOpen = categories.every(c => open.has(c.id))
  const editorFor = (f: Form, product?: ProductRow) => (
    <ProductEditor key={f.kind === 'edit' ? f.id : `new-${f.categoryId}`} product={product} categoryId={f.kind === 'create' ? f.categoryId : null}
                   categories={categories} allNames={allNames} onDone={() => setForm(null)} onSaved={reveal} />
  )

  const categoryActions = (n: Node) => {
    const own = n.cat!.source !== 'yaml'
    return [
      { label: 'Unterkategorie', icon: 'plus' as const, hidden: n.isLeaf && n.products.length > 0, onClick: () => setCatForm({ kind: 'sub', id: n.id }) },
      { label: 'Übernehmen', icon: 'check' as const, hidden: n.cat!.confirmed, onClick: () => catChange(api.editCategory(n.id, { confirmed: true }), 'Übernommen') },
      { label: 'Umbenennen', icon: 'edit' as const, hidden: !own, onClick: () => setCatForm({ kind: 'rename', id: n.id }) },
      { label: 'Löschen', icon: 'trash' as const, danger: true, hidden: !own || n.count > 0 || n.children.length > 0,
        onClick: () => confirm(`Kategorie „${n.name}“ löschen?`) && catChange(api.deleteCategory(n.id), 'Gelöscht') },
    ]
  }

  const branch = (n: Node, depth: number) => {
    const isOpen = searching || open.has(n.id)
    return (
      <li key={n.id}>
        {catForm?.kind === 'rename' && catForm.id === n.id
          ? <div style={{ paddingLeft: indent(depth, 0.25) }}><NameForm initial={n.name} label="Umbenennen" onCancel={() => setCatForm(null)}
                                                                      onSubmit={name => catChange(api.editCategory(n.id, { name }), 'Umbenannt')} /></div>
          : <div className="flex items-center rounded-lg hover:bg-white/5">
          <button className="flex min-w-0 flex-1 items-center gap-2 py-2 pr-2 text-left" style={{ paddingLeft: indent(depth, 0.25) }}
                  aria-expanded={isOpen} onClick={() => toggle(n.id)}>
            <Icon name="right" className={`size-4 shrink-0 text-muted transition-transform ${isOpen ? 'rotate-90' : ''}`} />
            <span className={`min-w-0 flex-1 break-words ${depth === 0 ? 'font-semibold' : ''} ${n.count ? '' : 'text-muted'}`}>
              {n.name}{n.cat && !n.cat.confirmed && <span className="badge ml-1.5 bg-violet-400/15 text-violet-300">Neu</span>}</span>
            <span className="flex items-center gap-0.5 text-xs text-faint"><Icon name="tag" className="size-3" />{n.count}</span>
            {depth === 0 && <span className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-white/5 sm:block">
              <span className="block h-full rounded-full bg-gradient-to-r from-blue-500 to-cyan-400" style={{ width: `${(n.spent / max) * 100}%` }} /></span>}
            <span className="w-[4.5rem] text-right tabular-nums">{eur(n.spent)}</span>
          </button>
          {n.cat && (isOpen || !n.cat.confirmed) && <Menu label={`${n.name}: Kategorie-Aktionen`} items={categoryActions(n)} />}
        </div>}
        {catForm?.kind === 'sub' && catForm.id === n.id && (
          <div style={{ paddingLeft: indent(depth + 1, 1.25) }}>
            <NameForm label="Neue Unterkategorie" onCancel={() => setCatForm(null)}
                      onSubmit={name => { setOpen(o => new Set(o).add(n.id)); catChange(api.createCategory(n.id, name), 'Kategorie angelegt') }} />
          </div>)}
        {isOpen && <ul>
          {n.children.map(c => branch(c, depth + 1))}
          {n.products.map(p => (
            <li key={p.id} style={{ paddingLeft: indent(depth + 1, 1.25) }}>
              {form?.kind === 'edit' && form.id === p.id ? editorFor(form, p) : (
                <div className="flex items-center gap-2 rounded-lg py-1 pr-1 text-sm hover:bg-white/5">
                  <Link to="/products/$id" params={{ id: String(p.id) }} className="min-w-0 flex-1 break-words text-cyan-200 hover:underline">{p.name}</Link>
                  <span className="hidden text-xs text-faint sm:inline">{p.last_bought ? fmtDate(p.last_bought) : 'nie gekauft'}</span>
                  <span className="w-[4.5rem] text-right tabular-nums text-muted">{eur(p.spent)}</span>
                  <Menu label={`${p.name}: Aktionen`} items={[
                    { label: 'Bearbeiten', icon: 'edit', onClick: () => setForm({ kind: 'edit', id: p.id }) },
                    { label: 'Assistent', icon: 'sparkles', onClick: () => openAssistant({ product_id: p.id }, `Produkt: ${p.name}`) },
                    { label: 'Löschen', icon: 'trash', danger: true, hidden: p.purchases > 0,
                      onClick: () => confirm(`„${p.name}“ löschen?`) && remove.mutate(p.id) },
                  ]} />
                </div>)}
            </li>))}
          {n.isLeaf && (
            <li style={{ paddingLeft: indent(depth + 1, 1.25) }}>
              {form?.kind === 'create' && form.categoryId === n.id ? editorFor(form)
                : <button className="flex items-center gap-1 rounded px-2 py-1 text-xs text-cyan-300 hover:bg-white/5" onClick={() => setForm({ kind: 'create', categoryId: n.id })}><Icon name="plus" className="size-3" />Produkt</button>}
            </li>)}
        </ul>}
      </li>
    )
  }

  return (
    <div className="card">
      <div className="mb-2 flex items-center gap-2">
        <button className="btn mr-auto gap-1" onClick={() => setForm({ kind: 'create', categoryId: null })}><Icon name="plus" />Neues Produkt</button>
        <button className="btn-light !px-2" aria-label={allOpen ? 'Alle zuklappen' : 'Alle aufklappen'}
                onClick={() => setOpen(allOpen ? new Set() : new Set([...categories.map(c => c.id), NONE]))}><Icon name="expandAll" /></button>
      </div>
      {form?.kind === 'create' && form.categoryId === null && editorFor(form)}
      {roots.length ? <ul>{roots.map(r => branch(r, 0))}</ul> : <p className="text-sm text-muted">Keine Produkte gefunden.</p>}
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
      toast('Gespeichert', { kind: 'ok' })
      onDone()
    },
    onError: toastError,
  })
  const mergesInto = product && name.trim().toLowerCase() !== product.name.toLowerCase() && allNames.some(n => n.toLowerCase() === name.trim().toLowerCase())
  return (
    <form className="my-1 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-white/5 p-2 text-sm"
          onSubmit={e => { e.preventDefault(); if (name.trim() && cat) save.mutate() }}>
      <input className="input min-w-0 flex-1" aria-label="Produktname" placeholder="Produktname" list="product-names" value={name} autoFocus
             onChange={e => setName(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') onDone() }} />
      <CategoryPicker categories={categories} value={cat} onChange={setCat} />
      <button className="btn" disabled={!name.trim() || !cat || save.isPending}>{product ? (mergesInto ? 'Zusammenführen' : 'Speichern') : 'Anlegen'}</button>
      <button type="button" className="btn-light" onClick={onDone}>Abbrechen</button>
      {product && (mergesInto
        ? <p className="flex w-full items-center gap-1 text-xs text-amber-300"><Icon name="alert" className="size-3" />Gibt es schon – wird zusammengeführt</p>
        : <p className="flex w-full items-center gap-1 text-xs text-muted">Zusammenführen<Hint text="Den Namen eines anderen Produkts eingeben: alle Käufe wandern dorthin." /></p>)}
      <datalist id="product-names">{allNames.map(n => <option key={n} value={n} />)}</datalist>
    </form>
  )
}

export function NameForm({ initial = '', label, onSubmit, onCancel }: { initial?: string; label: string; onSubmit: (name: string) => void; onCancel: () => void }) {
  const [name, setName] = useState(initial)
  return (
    <form className="my-1 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-white/5 p-2 text-sm"
          onSubmit={e => { e.preventDefault(); if (name.trim()) onSubmit(name.trim()) }}>
      <input className="input min-w-0 flex-1" aria-label={label} placeholder={label} value={name} autoFocus
             onChange={e => setName(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') onCancel() }} />
      <button className="btn" disabled={!name.trim()}>Speichern</button>
      <button type="button" className="btn-light" onClick={onCancel}>Abbrechen</button>
    </form>
  )
}
