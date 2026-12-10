import { useState } from 'react'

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
