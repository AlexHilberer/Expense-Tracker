// CSV download of the shown range in four levels of detail (plain links: the server builds the file).
import type { Range } from '../api'
import { Icon, type IconName } from './Icon'

const LEVELS: [string, string, IconName][] = [
  ['items', 'Positionen', 'list'], ['receipts', 'Belege', 'receipts'], ['products', 'Produkte', 'tag'], ['categories', 'Kategorien', 'overview'],
]

export function ExportMenu({ range }: { range: Range }) {
  const query = new URLSearchParams(Object.entries(range).filter((e): e is [string, string] => !!e[1])).toString()
  return (
    <details className="relative">
      <summary className="btn-light cursor-pointer list-none select-none gap-1" aria-label="Export (CSV)"><Icon name="download" />CSV</summary>
      <div className="absolute right-0 z-20 mt-2 w-56 max-w-[calc(100vw-2rem)] space-y-0.5 rounded-xl border border-line bg-surface-2 p-1 shadow-2xl shadow-black/40">
        {LEVELS.map(([level, title, icon]) => (
          <a key={level} href={`/api/export/${level}?${query}`} download className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm hover:bg-white/5">
            <Icon name={icon} className="text-muted" />{title}
          </a>
        ))}
        <p className="px-3 pb-1 pt-1.5 text-[11px] text-faint">Zeitraum wie angezeigt · Excel-tauglich</p>
      </div>
    </details>
  )
}
