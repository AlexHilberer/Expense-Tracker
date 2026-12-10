import type { Reason } from '../api'
import { Icon, type IconName } from './Icon'

type Look = { label: string; icon: IconName; cls: string }
const LOOK: Record<string, Look> = {
  queued: { label: 'Läuft', icon: 'spinner', cls: 'bg-cyan-400/15 text-cyan-300' },
  processing: { label: 'Läuft', icon: 'spinner', cls: 'bg-cyan-400/15 text-cyan-300' },
  done: { label: 'Fertig', icon: 'check', cls: 'bg-emerald-400/15 text-emerald-300' },
  needs_review: { label: 'Prüfen', icon: 'alert', cls: 'bg-amber-400/15 text-amber-300' },
  duplicate: { label: 'Duplikat', icon: 'copy', cls: 'bg-violet-400/15 text-violet-300' },
  duplicate_file: { label: 'Schon da', icon: 'copy', cls: 'bg-violet-400/15 text-violet-300' },
  failed: { label: 'Fehler', icon: 'error', cls: 'bg-rose-400/15 text-rose-300' },
}

export function StatusPill({ status, compact = false }: { status: string; compact?: boolean }) {
  const l = LOOK[status] ?? { label: status, icon: 'info', cls: 'bg-white/10 text-muted' }
  return (
    <span className={`badge ${l.cls}`} title={compact ? l.label : undefined}>
      <Icon name={l.icon} className="size-3" />{!compact && l.label}
    </span>
  )
}

const CHECK: Record<string, string> = {
  total_present: 'Summe fehlt', sum: 'Summe passt nicht', qty_x_price: 'Menge × Preis ≠ Betrag',
  source_rows: 'Zeilenbezug fehlt', ocr_crosscheck: 'Text weicht ab', date_present: 'Datum fehlt',
}

export function reasonIcon(r: Reason): { icon: IconName; cls: string } {
  if (r.kind === 'duplicate') return { icon: 'copy', cls: 'text-violet-300' }
  if (r.kind === 'products') return { icon: 'tag', cls: 'text-amber-300' }
  if (r.check === 'date_present') return { icon: 'calendar', cls: 'text-rose-300' }
  return { icon: 'alert', cls: 'text-rose-300' }
}

export function reasonText(r: Reason) {
  if (r.kind === 'duplicate') return 'Evtl. doppelt'
  if (r.kind === 'products') return `${r.count} ${r.count === 1 ? 'Produkt' : 'Produkte'} unsicher`
  return CHECK[r.check ?? ''] ?? r.check ?? ''
}
