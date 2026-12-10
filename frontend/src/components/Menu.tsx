import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Icon, type IconName } from './Icon'

export type MenuItem = { label: string; icon: IconName; onClick: () => void; danger?: boolean; hidden?: boolean }

export function Menu({ items, label = 'Mehr', trigger }: { items: MenuItem[]; label?: string; trigger?: ReactNode }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: Event) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-label={label} aria-expanded={open} onClick={() => setOpen(o => !o)}
              className={trigger ? 'rounded-full' : 'btn-light !px-2'}>{trigger ?? <Icon name="more" className="size-5" />}</button>
      {open && (
        <div role="menu" className="absolute right-0 z-30 mt-2 w-52 rounded-xl border border-line bg-surface-2 p-1 shadow-xl shadow-black/40">
          {items.filter(i => !i.hidden).map(i => (
            <button key={i.label} role="menuitem" type="button" onClick={() => { setOpen(false); i.onClick() }}
                    className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm hover:bg-white/5 ${i.danger ? 'text-rose-300' : 'text-ink'}`}>
              <Icon name={i.icon} className="size-4" />{i.label}
            </button>))}
        </div>)}
    </div>
  )
}
