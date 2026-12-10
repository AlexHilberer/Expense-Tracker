import type { Stage } from '../api'
import { Icon, type IconName } from './Icon'

const STEPS: { icon: IconName; label: string }[] = [
  { icon: 'upload', label: 'Hochladen' }, { icon: 'scan', label: 'Lesen' },
  { icon: 'sparkles', label: 'Auswerten' }, { icon: 'tag', label: 'Zuordnen' },
]
const AT: Record<Stage | 'local', number> = { local: 0, queued: 1, ocr: 1, reading: 2, checking: 2, matching: 3, done: 4 }

export function stageText(stage: Stage | 'local', position?: number | null) {
  if (stage === 'local') return 'Wartet auf Upload'
  if (stage === 'queued') return position && position > 1 ? `Wartet · Platz ${position}` : 'Gleich dran'
  if (stage === 'checking') return 'Prüft nach'
  return STEPS[AT[stage]]?.label ?? 'Fertig'
}

export function UploadSteps({ stage }: { stage: Stage | 'local' }) {
  const at = AT[stage]
  return (
    <ol className="flex items-center gap-1" aria-label={`Schritt ${Math.min(at + 1, 4)} von 4`}>
      {STEPS.map((s, i) => (
        <li key={s.icon} className="flex items-center gap-1">
          {i > 0 && <span className={`h-px w-3 ${i <= at ? 'bg-cyan-400/60' : 'bg-line'}`} />}
          <span title={s.label}
                className={`grid size-6 place-items-center rounded-full ${i < at ? 'bg-cyan-400/20 text-cyan-300'
                  : i === at ? 'bg-cyan-400/25 text-cyan-200 ring-1 ring-cyan-300/60 animate-pulse' : 'bg-white/5 text-faint'}`}>
            <Icon name={i < at ? 'check' : s.icon} className="size-3.5" />
          </span>
        </li>))}
    </ol>
  )
}
