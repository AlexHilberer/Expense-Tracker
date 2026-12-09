const PATHS = {
  overview: 'M3 13h4v8H3zM10 8h4v13h-4zM17 3h4v18h-4z',
  analyse: 'M3 3v18h18M7 15l4-4 3 3 6-7',
  capture: 'M4 8h3l2-3h6l2 3h3v12H4zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  receipts: 'M6 2h12v20l-3-2-3 2-3-2-3 2zM9 7h6M9 11h6M9 15h4',
  review: 'M9 12l2 2 4-4M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z',
  products: 'M20 12l-8 8-9-9V3h8zM7.5 7.5h.01',
  left: 'M15 18l-6-6 6-6', right: 'M9 18l6-6-6-6', close: 'M6 6l12 12M18 6L6 18',
  up: 'M7 17L17 7M9 7h8v8', down: 'M7 7l10 10M17 9v8H9', arrow: 'M5 12h14M13 6l6 6-6 6',
} as const

export function Icon({ name, className = 'size-4' }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <path d={PATHS[name]} />
    </svg>
  )
}
