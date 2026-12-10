import { useState } from 'react'
import { Icon } from './Icon'

// Longer explanations stay out of the layout until tapped (tooltips never show on touch).
export function Hint({ text, label = 'Info' }: { text: string; label?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <span className="relative inline-flex align-middle">
      <button type="button" aria-label={label} aria-expanded={open} onClick={e => { e.preventDefault(); e.stopPropagation(); setOpen(o => !o) }}
              className="grid size-6 place-items-center rounded-full text-faint hover:text-ink">
        <Icon name="info" className="size-4" />
      </button>
      {open && (
        <span role="note" onClick={() => setOpen(false)}
              className="absolute left-1/2 top-7 z-30 w-60 -translate-x-1/2 rounded-xl border border-line bg-surface-2 p-3 text-xs font-normal normal-case [overflow-wrap:anywhere] tracking-normal text-ink shadow-xl shadow-black/40">
          {text}
        </span>)}
    </span>
  )
}
