// CSV download of the shown range in four levels of detail (plain links: the server builds the file).
import type { Range } from '../api'

const LEVELS = [
  ['items', 'Positionen', 'jede gekaufte Zeile mit Produkt und Kategorie'],
  ['receipts', 'Belege', 'ein Eintrag pro Einkauf'],
  ['products', 'Produkte', 'Summen und Ø-Preis pro Produkt'],
  ['categories', 'Kategorien', 'Summen pro Kategorie'],
] as const

export function ExportMenu({ range }: { range: Range }) {
  const query = new URLSearchParams(Object.entries(range).filter((e): e is [string, string] => !!e[1])).toString()
  return (
    <details className="relative">
      <summary className="btn-light cursor-pointer list-none select-none">Export (CSV) ▾</summary>
      <div className="card absolute right-0 z-20 mt-2 w-72 max-w-[calc(100vw-2rem)] space-y-1 !bg-surface-2 !p-2 shadow-2xl">
        {LEVELS.map(([level, title, hint]) => (
          <a key={level} href={`/api/export/${level}?${query}`} download className="block rounded-lg px-3 py-2 hover:bg-white/5">
            <div className="text-sm font-medium">{title}</div>
            <div className="text-xs text-muted">{hint}</div>
          </a>
        ))}
        <p className="px-3 pb-1 pt-2 text-[11px] text-faint">Für den gewählten Zeitraum · Excel (Deutsch): Trennzeichen „;“, Dezimalkomma.</p>
      </div>
    </details>
  )
}
