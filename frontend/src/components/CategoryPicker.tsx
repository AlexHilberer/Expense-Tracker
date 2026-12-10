import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Category } from '../api'
import { Icon } from './Icon'
import { toastError } from './Toast'

// Walk the category tree level by level instead of scrolling through every full path; products live only in leaves.
export function CategoryPicker({ categories, value, onChange }: { categories: Category[]; value: string; onChange: (id: string) => void }) {
  const byId = new Map(categories.map(c => [c.id, c]))
  const selected = byId.get(value)
  const [open, setOpen] = useState(false)
  const [at, setAt] = useState<string | null>(selected?.parent_id ?? null)
  const [query, setQuery] = useState('')
  const [newName, setNewName] = useState<string | null>(null)
  const qc = useQueryClient()
  const here = at ? byId.get(at) : undefined
  const q = query.trim().toLowerCase()
  const shown = q
    ? categories.filter(c => c.is_leaf && (c.path.toLowerCase().includes(q) || c.synonyms.some(s => s.toLowerCase().includes(q)))).slice(0, 30)
    : categories.filter(c => c.parent_id === at).sort((a, b) => a.name.localeCompare(b.name, 'de'))
  const choose = (c: Category) => {
    if (!c.is_leaf) { setAt(c.id); setQuery(''); return }
    onChange(c.id); setOpen(false); setQuery('')
  }
  const create = (parent: string, name: string) => void api.createCategory(parent, name).then(c => {
    setNewName(null); onChange(c.id); setOpen(false)
    void qc.invalidateQueries({ queryKey: ['categories'] })
  }, toastError)

  if (!open) return (
    <button type="button" className="input flex w-full min-w-0 items-center gap-2 text-left" aria-label="Kategorie wählen"
            onClick={() => { setAt(selected?.parent_id ?? null); setOpen(true) }}>
      <span className={`min-w-0 flex-1 break-words ${selected ? '' : 'text-faint'}`}>{selected ? selected.path : 'Kategorie wählen'}</span>
      <Icon name="right" className="shrink-0 text-faint" />
    </button>
  )
  return (
    <div className="w-full rounded-xl border border-line bg-surface-2 p-2 text-sm normal-case tracking-normal text-ink" role="group" aria-label="Kategorie wählen">
      <div className="flex items-center gap-1">
        <button type="button" className="btn-light !px-2" aria-label="Zurück" onClick={() => (here && !q ? setAt(here.parent_id) : setOpen(false))}>
          <Icon name={here && !q ? 'left' : 'close'} />
        </button>
        <span className="min-w-0 flex-1 break-words px-1 font-medium">{q ? 'Suche' : here?.path ?? 'Kategorien'}</span>
      </div>
      <input className="input mt-2 w-full" placeholder="Kategorie suchen" aria-label="Kategorie suchen" value={query} onChange={e => setQuery(e.target.value)} />
      <ul className="mt-1 max-h-72 overflow-y-auto">
        {shown.map(c => (
          <li key={c.id}>
            <button type="button" onClick={() => choose(c)}
                    className={`flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left hover:bg-white/5 ${c.id === value ? 'text-violet-300' : ''}`}>
              <span className="min-w-0 flex-1 break-words">{q ? c.path : c.name}</span>
              {c.is_leaf ? c.id === value && <Icon name="check" className="shrink-0" /> : <Icon name="right" className="shrink-0 text-faint" />}
            </button>
          </li>))}
        {!shown.length && <li className="px-2 py-2 text-faint">Nichts gefunden</li>}
      </ul>
      {here && !q && (newName === null
        ? <button type="button" className="mt-1 flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-cyan-300 hover:bg-white/5" onClick={() => setNewName('')}>
            <Icon name="plus" className="shrink-0" />Neue Kategorie</button>
        : <div className="mt-1 flex items-center gap-2">
            <input className="input min-w-0 flex-1" aria-label="Name der neuen Kategorie" placeholder={`Neu in ${here.name}`} value={newName} autoFocus
                   onChange={e => setNewName(e.target.value)}
                   onKeyDown={e => { if (e.key === 'Enter' && newName.trim()) { e.preventDefault(); create(here.id, newName.trim()) } if (e.key === 'Escape') setNewName(null) }} />
            <button type="button" className="btn !px-2.5" aria-label="Kategorie anlegen" disabled={!newName.trim()} onClick={() => create(here.id, newName.trim())}><Icon name="check" /></button>
          </div>)}
    </div>
  )
}
