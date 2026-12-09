import { contains, label, parseIso, type Period, type PeriodKind } from '../period'
import { Icon } from './Icon'

const KINDS: [PeriodKind, string][] = [['week', 'Woche'], ['month', 'Monat'], ['year', 'Jahr']]

export function PeriodSwitcher({ period, onKind, onShift, onToday }: {
  period: Period; onKind: (k: PeriodKind) => void; onShift: (n: number) => void; onToday: () => void
}) {
  const { title, sub } = label(period)
  const isCurrent = contains(period, parseIso(undefined))
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="flex items-center gap-1">
        <button className="btn-light !p-2" aria-label="vorheriger Zeitraum" onClick={() => onShift(-1)}><Icon name="left" /></button>
        <div className="min-w-36 text-center px-2">
          <div className="text-2xl md:text-3xl font-semibold tracking-tight bg-gradient-to-r from-white to-violet-200 bg-clip-text text-transparent">{title}</div>
          <div className="text-xs text-muted">{sub}</div>
        </div>
        <button className="btn-light !p-2" aria-label="nächster Zeitraum" disabled={isCurrent} onClick={() => onShift(1)}><Icon name="right" /></button>
      </div>
      <div className="seg">
        {KINDS.map(([k, l]) => <button key={k} aria-pressed={period.kind === k} onClick={() => onKind(k)}>{l}</button>)}
      </div>
      {!isCurrent && <button className="btn-light" onClick={onToday}>Heute</button>}
    </div>
  )
}
