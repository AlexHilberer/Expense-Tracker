// Calendar periods for the dashboard: ISO weeks (KW, Monday first), months, years.
export type PeriodKind = 'week' | 'month' | 'year'
export type Period = { kind: PeriodKind; from: Date; to: Date }

const MONTHS = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']
export const WEEKDAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']

const day = (y: number, m: number, d: number) => new Date(y, m, d)
const addDays = (d: Date, n: number) => day(d.getFullYear(), d.getMonth(), d.getDate() + n)

export const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export function parseIso(s: string | undefined): Date {
  const m = s?.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  const now = new Date()
  return m ? day(+m[1], +m[2] - 1, +m[3]) : day(now.getFullYear(), now.getMonth(), now.getDate())
}

export function isoWeek(d: Date): { week: number; year: number } {
  const thursday = addDays(d, 3 - ((d.getDay() + 6) % 7))
  const jan4 = day(thursday.getFullYear(), 0, 4)
  return { week: 1 + Math.round(((+thursday - +jan4) / 86400000 - 3 + ((jan4.getDay() + 6) % 7)) / 7), year: thursday.getFullYear() }
}

export function periodOf(kind: PeriodKind, anchor: Date): Period {
  if (kind === 'week') {
    const from = addDays(anchor, -((anchor.getDay() + 6) % 7))
    return { kind, from, to: addDays(from, 6) }
  }
  if (kind === 'month') return { kind, from: day(anchor.getFullYear(), anchor.getMonth(), 1), to: day(anchor.getFullYear(), anchor.getMonth() + 1, 0) }
  return { kind, from: day(anchor.getFullYear(), 0, 1), to: day(anchor.getFullYear(), 11, 31) }
}

export function shift(p: Period, n: number): Period {
  if (p.kind === 'week') return periodOf('week', addDays(p.from, 7 * n))
  if (p.kind === 'month') return periodOf('month', day(p.from.getFullYear(), p.from.getMonth() + n, 1))
  return periodOf('year', day(p.from.getFullYear() + n, 0, 1))
}

export const range = (p: Period) => ({ date_from: iso(p.from), date_to: iso(p.to) })
export const contains = (p: Period, d: Date) => d >= p.from && d <= p.to
export const days = (p: Period) => Array.from({ length: Math.round((+p.to - +p.from) / 86400000) + 1 }, (_, i) => addDays(p.from, i))

const short = (d: Date) => `${d.getDate()}.${d.getMonth() + 1}.`
export function label(p: Period): { title: string; sub: string } {
  if (p.kind === 'week') {
    const { week, year } = isoWeek(p.from)
    return { title: `KW ${week}`, sub: `${short(p.from)} – ${short(p.to)}${year}` }
  }
  if (p.kind === 'month') return { title: MONTHS[p.from.getMonth()], sub: String(p.from.getFullYear()) }
  return { title: String(p.from.getFullYear()), sub: 'Gesamtjahr' }
}
export const monthName = (m: number) => MONTHS[m]
/** '7.12. – 13.12.2026' for a date range in ISO form. */
export const rangeText = (from: string, to: string) => `${short(parseIso(from))} – ${short(parseIso(to))}${parseIso(to).getFullYear()}`

/** Part of the period already elapsed (1 for past periods), for a fair comparison with the previous one. */
export function elapsedDays(p: Period, today = parseIso(undefined)): number {
  if (today < p.from) return 0
  return days(p).filter(d => d <= today).length
}

/** Previous period, cut at the same point if the current one is still running ("bis heute" vs "bis vor einer Woche"). */
export function comparison(p: Period, today = parseIso(undefined)): Period {
  const prev = shift(p, -1)
  if (!contains(p, today)) return prev
  const cut = p.kind === 'week' ? addDays(today, -7)
    : p.kind === 'month' ? day(prev.from.getFullYear(), prev.from.getMonth(), Math.min(today.getDate(), prev.to.getDate()))
    : day(today.getFullYear() - 1, today.getMonth(), today.getDate())
  return { ...prev, to: cut }
}
export const PREV_LABEL: Record<PeriodKind, string> = { week: 'Vorwoche', month: 'Vormonat', year: 'Vorjahr' }

/** Start of the previous month to today: the default of the free range and insights views. */
export function defaultRange(today: Date) {
  return monthsBack(today, 1)
}

/** Today as YYYY-MM-DD in local time. */
export const todayIso = () => iso(new Date())

/** From the 1st of the month `months` back (0 = this month) to today. */
export function monthsBack(today: Date, months: number) {
  return { date_from: iso(new Date(today.getFullYear(), today.getMonth() - months, 1)), date_to: iso(today) }
}

/** Axis label of a time bucket: KW for weeks, "Nov 26" for months, "3.11." for days. */
export function bucketLabel(bucket: string, granularity?: 'day' | 'week' | 'month') {
  const d = parseIso(bucket)
  if (granularity === 'week') return `KW ${isoWeek(d).week}`
  if (granularity === 'month') return `${monthName(d.getMonth()).slice(0, 3)} ${String(d.getFullYear()).slice(2)}`
  return `${d.getDate()}.${d.getMonth() + 1}.`
}
