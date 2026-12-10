import type { ReceiptJson } from '../../api'

type Patch = Record<string, unknown>
const patchAt = <T>(list: T[], i: number, patch: Patch) => list.map((x, j) => (j === i ? { ...x, ...patch } : x))

/** Draft updaters for one line, one discount of a line, or one receipt-level adjustment. */
export const patchLine = (i: number, patch: Patch) => (d: ReceiptJson): ReceiptJson => ({ ...d, lines: patchAt(d.lines, i, patch) })
export const patchDiscount = (line: { discounts: unknown[] }, k: number, patch: Patch) => ({ discounts: patchAt(line.discounts, k, patch) })
export const patchAdjustment = (i: number, patch: Patch) => (d: ReceiptJson): ReceiptJson => ({ ...d, receipt_adjustments: patchAt(d.receipt_adjustments, i, patch) })
