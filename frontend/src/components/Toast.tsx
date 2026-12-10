import { Link } from '@tanstack/react-router'
import { useSyncExternalStore } from 'react'
import { Icon, type IconName } from './Icon'

type Kind = 'info' | 'ok' | 'warn' | 'error'
type Toast = { id: number; text: string; kind: Kind; to?: string; search?: Record<string, unknown> }
let toasts: Toast[] = []
let seq = 0
const listeners = new Set<() => void>()
const emit = () => listeners.forEach(l => l())

export function toast(text: string, opts: { kind?: Kind; to?: string; search?: Record<string, unknown> } = {}) {
  const t = { id: ++seq, text, kind: opts.kind ?? 'info', to: opts.to, search: opts.search }
  toasts = [...toasts.slice(-2), t]
  emit()
  setTimeout(() => { toasts = toasts.filter(x => x.id !== t.id); emit() }, t.kind === 'error' ? 6000 : 3500)
}

export const toastError = (e: unknown) => toast(friendly(e), { kind: 'error' })

function friendly(e: unknown) {
  const m = String(e)
  if (/Failed to fetch|NetworkError/i.test(m)) return 'Keine Verbindung'
  if (/\b401\b/.test(m)) return 'Bitte neu anmelden'
  if (/\b404\b/.test(m)) return 'Nicht gefunden'
  if (/\b(400|422)\b/.test(m)) return 'Eingabe ungültig'
  return 'Etwas ist schiefgelaufen'
}

const LOOK: Record<Kind, { icon: IconName; cls: string }> = {
  info: { icon: 'spinner', cls: 'text-cyan-300' }, ok: { icon: 'check', cls: 'text-emerald-300' },
  warn: { icon: 'alert', cls: 'text-amber-300' }, error: { icon: 'error', cls: 'text-rose-300' },
}

export function Toaster() {
  const list = useSyncExternalStore(f => { listeners.add(f); return () => listeners.delete(f) }, () => toasts)
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-20 z-50 flex flex-col items-center gap-2 px-3 md:bottom-6 md:left-60" aria-live="polite">
      {list.map(t => {
        const body = <><Icon name={LOOK[t.kind].icon} className={`size-4 ${LOOK[t.kind].cls}`} /><span>{t.text}</span>{t.to && <Icon name="right" className="size-4 text-muted" />}</>
        const cls = 'pointer-events-auto flex max-w-sm items-center gap-2 rounded-xl border border-line bg-surface-2 px-4 py-2.5 text-sm shadow-xl shadow-black/40'
        return t.to ? <Link key={t.id} to={t.to} search={t.search} className={cls}>{body}</Link> : <div key={t.id} className={cls}>{body}</div>
      })}
    </div>
  )
}
