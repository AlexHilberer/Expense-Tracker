import { useState, type ReactNode } from 'react'
import { SPECIAL_KEYS, type Category } from '../api'
import { Icon } from './Icon'

// Tree with checkboxes at every depth; a checked child is split out of its checked parent.
export function CategoryChecklist({ categories, selected, onChange }: {
  categories: Category[]; selected: Set<string>; onChange: (next: Set<string>) => void
}) {
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const children = (parent: string | null) => categories.filter(c => c.parent_id === parent).sort((a, b) => a.name.localeCompare(b.name, 'de'))
  const toggle = (id: string) => { const n = new Set(selected); if (n.has(id)) n.delete(id); else n.add(id); onChange(n) }
  const expand = (id: string) => setOpen(o => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n })

  const row = (id: string, label: string, depth: number, hasKids: boolean) => (
    <li key={id} className="flex items-center gap-1" style={{ paddingLeft: depth * 16 }}>
      {hasKids
        ? <button type="button" className="rounded p-1.5 text-faint hover:text-ink" aria-label={open.has(id) ? 'Zuklappen' : 'Aufklappen'} aria-expanded={open.has(id)}
                  onClick={() => expand(id)}><Icon name={open.has(id) ? 'expand' : 'right'} /></button>
        : <span className="w-7 shrink-0" />}
      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-lg px-1 py-1.5 hover:bg-white/5">
        <input type="checkbox" className="size-4 shrink-0 accent-violet-500" checked={selected.has(id)} onChange={() => toggle(id)} />
        <span className="min-w-0 break-words">{label}</span>
      </label>
    </li>
  )
  const tree = (parent: string | null, depth: number): ReactNode[] => children(parent).flatMap(c => {
    const kids = children(c.id).length > 0
    return [row(c.id, c.name, depth, kids), ...(kids && open.has(c.id) ? tree(c.id, depth + 1) : [])]
  })
  const found = q ? categories.filter(c => c.path.toLowerCase().includes(q) || c.synonyms.some(s => s.toLowerCase().includes(q))).slice(0, 40) : []

  return (
    <div className="w-full rounded-xl border border-line bg-surface-2 p-2 text-sm" role="group" aria-label="Kategorien wählen">
      <input className="input w-full" placeholder="Kategorie suchen" aria-label="Kategorie suchen" value={query} onChange={e => setQuery(e.target.value)} />
      <ul className="mt-1 max-h-80 overflow-y-auto">
        {q ? found.map(c => row(c.id, c.path, 0, false)) : [...tree(null, 0), ...SPECIAL_KEYS.map(([k, l]) => row(k, l, 0, false))]}
        {q && !found.length && <li className="px-2 py-2 text-faint">Nichts gefunden</li>}
      </ul>
    </div>
  )
}
