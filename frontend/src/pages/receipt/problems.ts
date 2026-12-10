// Turns check results into "where": issues per table line, a state per OCR row, and a problem list.
import type { Item, ReceiptJson, Row, Validation } from '../../api'
import type { RowMark } from '../../components/ReceiptImage'

export type Issue = { level: 'error' | 'warn'; text: string }
export type Problem = { key: string; level: 'error' | 'warn' | 'uncovered'; text: string; line?: number; row?: string }

const LINE_TEXT: Record<string, string> = {
  ocr_crosscheck: 'Betrag nicht im Bon', qty_x_price: 'Menge × Preis ≠ Betrag', source_rows: 'Bonzeile fehlt',
}
const RECEIPT_TEXT: Record<string, string> = {
  total_present: 'Summe fehlt', sum: 'Summe passt nicht', ocr_crosscheck: 'Betrag nicht im Bon', source_rows: 'Bonzeile fehlt',
}

export const lineRows = (l: ReceiptJson['lines'][number]): string[] =>
  [...(l.source_rows ?? []), ...(l.discounts ?? []).flatMap((d: any) => d.source_rows ?? [])]

export function analyse(draft: ReceiptJson, v: Validation | null, items: (Item | undefined)[], rows: Row[] | null) {
  const issues = new Map<number, Issue[]>()
  const add = (i: number, x: Issue) => issues.set(i, [...(issues.get(i) ?? []), x])
  const problems: Problem[] = []
  const errorRows = new Set<string>()
  for (const c of v?.checks ?? []) {
    if (c.status !== 'fail' || c.check === 'vat_per_rate') continue   // VAT is internal only
    const lines = c.lines ?? []
    lines.forEach(i => add(i, { level: 'error', text: LINE_TEXT[c.check] ?? c.check }))
    lines.forEach(i => problems.push({ key: `${c.check}-${i}`, level: 'error', line: i,
                                        text: `${draft.lines[i]?.raw_text || 'Zeile ' + (i + 1)}: ${LINE_TEXT[c.check] ?? c.check}` }))
    ;(c.rows ?? []).forEach(r => errorRows.add(r))
    if (!lines.length) problems.push({ key: c.check, level: 'error', row: c.rows?.[0], text: RECEIPT_TEXT[c.check] ?? c.check })
  }
  items.forEach((it, i) => {
    if (it?.needs_review) {
      const text = it.match_source === 'alias_check' ? 'Stark umbenannt · prüfen' : 'Produkt unsicher'
      add(i, { level: 'warn', text })
      problems.push({ key: `match-${i}`, level: 'warn', line: i, text: `${draft.lines[i]?.raw_text}: ${text}` })
    }
  })
  const marks: Record<string, RowMark> = {}
  draft.lines.forEach((l, i) => {
    const level = issues.get(i)?.some(x => x.level === 'error') ? 'error' : issues.get(i)?.length ? 'warn' : 'ok'
    for (const r of lineRows(l)) if (marks[r] !== 'error') marks[r] = level
  })
  for (const a of draft.receipt_adjustments) for (const r of a.source_rows ?? []) marks[r] ??= 'ok'
  errorRows.forEach(r => { marks[r] = 'error' })
  const text = new Map((rows ?? []).map(r => [r.id, r.text]))
  for (const r of v?.uncovered_rows ?? []) {
    if (marks[r]) continue
    marks[r] = 'uncovered'
    problems.push({ key: `row-${r}`, level: 'uncovered', row: r, text: text.get(r) ?? r })
  }
  return { issues, marks, problems }
}

/** 'Gurken 0,70 B' -> a new line with text, amount, VAT code and its row. */
export function lineFromRow(row: Row) {
  const m = row.text.match(/^(.*?)\s*(-?\d+[.,]\d{2})\s*([A-Z])?\s*\W*$/)   // trailing letter = VAT code, kept silently
  const amount = m ? Number(m[2].replace(',', '.')) : null
  return { raw_text: (m?.[1] ?? row.text).trim(), type: amount !== null && amount < 0 ? 'other' : 'product', quantity: null, unit: null,
           unit_price: null, line_total: amount, vat_code: m?.[3] ?? null, store_section: null, source_rows: [row.id], discounts: [] }
}

export const emptyLine = () => ({ raw_text: '', type: 'product', quantity: null, unit: null, unit_price: null, line_total: null,
  vat_code: null, store_section: null, source_rows: [] as string[], discounts: [] as any[] })

export function draftSum(d: ReceiptJson) {
  return d.lines.reduce((s, l) => s + (l.line_total ?? 0) + l.discounts.filter((x: any) => !x.already_included).reduce((t: number, x: any) => t + (x.amount ?? 0), 0), 0)
    + d.receipt_adjustments.reduce((s, a) => s + (a.amount ?? 0), 0)
}
