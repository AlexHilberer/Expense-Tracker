import type { Reason } from '../api'

const COLORS: Record<string, string> = {
  done: 'bg-emerald-400/15 text-emerald-300', needs_review: 'bg-amber-400/15 text-amber-300',
  duplicate: 'bg-white/10 text-muted', queued: 'bg-cyan-400/15 text-cyan-300', processing: 'bg-cyan-400/15 text-cyan-300',
  failed: 'bg-rose-400/15 text-rose-300', duplicate_file: 'bg-white/10 text-muted',
}
const LABEL: Record<string, string> = {
  done: 'fertig', needs_review: 'prüfen', duplicate: 'Duplikat', queued: 'wartet', processing: 'läuft', failed: 'Fehler',
  duplicate_file: 'gleiche Datei',
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${COLORS[status] ?? 'bg-white/10 text-muted'}`}>{LABEL[status] ?? status}</span>
}

const CHECK: Record<string, string> = {
  total_present: 'Summe fehlt', sum: 'Positionen ergeben nicht die Summe', qty_x_price: 'Menge × Preis passt nicht',
  source_rows: 'Zeilenbezug fehlt', ocr_crosscheck: 'Abgleich mit Texterkennung', date_present: 'Datum fehlt',
}

export function reasonText(r: Reason) {
  if (r.kind === 'duplicate') return `Mögliches Duplikat von #${r.receipt_id}`
  if (r.kind === 'products') return `${r.count} ${r.count === 1 ? 'Produkt' : 'Produkte'} unsicher`
  if (r.check === 'date_present') return CHECK.date_present
  return CHECK[r.check ?? ''] ?? r.check ?? ''
}
