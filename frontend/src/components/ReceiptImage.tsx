// Receipt photo(s) with OCR row overlays. Rows can carry a state (problem, unsure, not captured, ok); click -> onRowClick.
import { useEffect, useRef, useState } from 'react'
import type { Doc, Page, Row } from '../api'

export type RowMark = 'error' | 'warn' | 'uncovered' | 'ok'
export type Layer = 'problems' | 'all' | 'none'

const SEG = ['#60a5fa', '#fbbf24', '#34d399', '#c084fc']
const MARK: Record<RowMark, { fill: string; stroke: string; dash?: string }> = {
  error: { fill: 'rgba(235,98,99,.28)', stroke: '#eb6263' },
  warn: { fill: 'rgba(251,179,21,.22)', stroke: '#fbb315' },
  uncovered: { fill: 'rgba(152,135,239,.18)', stroke: '#9887ef', dash: '5 3' },
  ok: { fill: 'rgba(10,172,35,.07)', stroke: 'rgba(10,172,35,.45)' },
}
export const MARK_LABEL: Record<RowMark, string> = { error: 'Problem', warn: 'unsicher', uncovered: 'nicht erfasst', ok: 'erfasst' }
export const MARK_COLOR: Record<RowMark, string> = { error: '#eb6263', warn: '#fbb315', uncovered: '#9887ef', ok: '#0aac23' }

function DocImage({ doc, index, rows, page, highlight, marks, layer, onRowClick }: {
  doc: Doc; index: number; rows: Row[]; page?: Page; highlight: Set<string>; marks: Record<string, RowMark>; layer: Layer
  onRowClick?: (id: string) => void
}) {
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  const img = useRef<HTMLImageElement>(null)
  // measure on load AND on resize; a cached image may finish loading before onLoad is attached
  useEffect(() => {
    const el = img.current
    if (!el) return
    const measure = () => el.complete && el.naturalWidth > 0 && setSize({ w: el.clientWidth, h: el.clientHeight })
    measure()
    el.addEventListener('load', measure)
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => { el.removeEventListener('load', measure); ro.disconnect() }
  }, [doc.url])
  useEffect(() => {
    const first = ref.current?.querySelector('[data-hl="1"]')
    first?.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' })
  }, [highlight])
  if (doc.mime === 'application/pdf')   // rendered server-side: phones cannot embed PDFs
    return doc.page_urls.length
      ? <div className="space-y-2">{doc.page_urls.map((u, i) => <img key={u} src={u} alt={`${doc.filename} Seite ${i + 1}`} className="block w-full rounded-lg bg-white" />)}</div>
      : <a href={doc.url} target="_blank" rel="noreferrer" className="link text-sm">PDF öffnen</a>
  const scale = size && page ? size.w / page.width : 0
  const mine = rows.filter(r => (r.doc ?? 0) === index)
  return (
    <div ref={ref} className="relative">
      <img ref={img} src={doc.url} alt={doc.filename} className="w-full rounded-lg block" />
      {size && page && (
        <svg className="absolute inset-0" width={size.w} height={size.h}>
          {mine.flatMap(r => r.polygons.map((p, k) => {
            const on = highlight.has(r.id)
            const mark = marks[r.id]
            const shown = on || layer === 'all' || (layer === 'problems' && mark && mark !== 'ok')
            if (!shown) return null
            const pts = Array.from({ length: p.length / 2 }, (_, i) => `${p[2 * i] * scale},${p[2 * i + 1] * scale}`).join(' ')
            const m = mark ? MARK[mark] : null
            return <polygon key={r.id + k} points={pts} data-hl={on ? '1' : '0'} data-mark={mark ?? ''} onClick={() => onRowClick?.(r.id)}
              className="cursor-pointer transition-all" style={{
                fill: on ? 'rgba(34,211,238,.35)' : m?.fill ?? 'transparent',
                stroke: on ? '#22d3ee' : m?.stroke ?? SEG[(r.segment ?? 0) % SEG.length],
                strokeWidth: on ? 2.5 : m && mark !== 'ok' ? 1.6 : 0.8, strokeDasharray: on ? undefined : m?.dash }}>
              <title>{r.id}: {r.text}{mark ? ` (${MARK_LABEL[mark]})` : ''}</title></polygon>
          }))}
        </svg>
      )}
    </div>
  )
}

export function ReceiptImage({ docs, rows, pages, highlight = [], onRowClick, showAll = false, marks = {}, layer, zoom = 1 }: {
  docs: Doc[]; rows: Row[] | null; pages: Page[]; highlight?: string[]; onRowClick?: (id: string) => void; showAll?: boolean
  marks?: Record<string, RowMark>; layer?: Layer; zoom?: number
}) {
  const hl = new Set(highlight)
  if (!docs.length) return <p className="text-sm text-muted">Kein Bild (manuell erfasst).</p>
  return (
    <div className="space-y-2" style={{ width: `${zoom * 100}%` }}>
      {docs.map((d, i) => (
        <DocImage key={d.id} doc={d} index={i} rows={rows ?? []} page={pages.find(p => p.document_index === i)}
                  highlight={hl} marks={marks} layer={layer ?? (showAll ? 'all' : 'none')} onRowClick={onRowClick} />
      ))}
    </div>
  )
}
