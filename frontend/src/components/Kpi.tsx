import type { ReactNode } from 'react'
import { Icon } from './Icon'

/** Change against the comparison value; for spending, up is the unwelcome direction. */
export function Delta({ now, before }: { now: number; before: number }) {
  if (!before) return <span className="text-xs text-faint" title="im Vergleichszeitraum nichts ausgegeben">neu</span>
  const pct = ((now - before) / Math.abs(before)) * 100   // a negative base (deposit refunds) must not flip the sign
  const up = pct >= 0
  return (
    <span className={`inline-flex items-center gap-0.5 whitespace-nowrap text-xs font-medium ${Math.abs(pct) < 0.5 ? 'text-muted' : up ? 'text-up' : 'text-down'}`}>
      <Icon name={up ? 'up' : 'down'} className="size-3.5" />{up ? '+' : '−'}{Math.abs(pct).toLocaleString('de-DE', { maximumFractionDigits: 0 })} %
    </span>
  )
}

export function Kpi({ label, value, hint, delta, accent = false }: { label: string; value: string; hint?: ReactNode; delta?: ReactNode; accent?: boolean }) {
  return (
    <div className={`card relative overflow-hidden ${accent ? 'ring-1 ring-violet-400/30' : ''}`}>
      {accent && <div className="absolute -top-16 -right-16 size-40 rounded-full" style={{ background: 'radial-gradient(closest-side, rgb(124 58 237 / 0.28), transparent)' }} />}
      <div className="relative">
        <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
        <div className="mt-1 flex items-baseline gap-2">
          <span className="text-2xl md:text-[1.75rem] font-semibold tracking-tight">{value}</span>{delta}
        </div>
        {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
      </div>
    </div>
  )
}
