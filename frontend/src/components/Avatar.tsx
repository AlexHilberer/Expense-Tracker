import type { AddedBy } from '../api'

const initials = (name: string) => name.split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map(w => w[0]!.toUpperCase()).join('')

export function Avatar({ who, className = '' }: { who: AddedBy | null | undefined; className?: string }) {
  if (!who?.name) return null
  return (
    <span title={who.name} aria-label={`von ${who.name}`}
          className={`grid size-6 shrink-0 place-items-center rounded-full bg-violet-500/25 text-[10px] font-semibold text-violet-200 ${className}`}>
      {initials(who.name)}
    </span>
  )
}
