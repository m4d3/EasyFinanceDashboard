/** Date-range presets. They are anchored to the newest booking, not to today, so an
 * export that ends in March still shows a full "last 12 months". */
import { t } from "@/i18n"
import { daysBetween, formatDate, toDate } from "./format"

const PRESET_KEYS = ["month", "last-month", "3m", "6m", "12m", "ytd", "last-year", "all"] as const
export type PresetKey = (typeof PRESET_KEYS)[number] | "custom"
/**
 * `[key, label]` pairs. The label is a getter on the pair, not a stored string: the list lives for
 * the whole session, so each read must look the label up in the language current at that moment.
 */
export const presets: readonly (readonly [(typeof PRESET_KEYS)[number], string])[] = PRESET_KEYS.map(key => {
  const pair = [key, ""] as [(typeof PRESET_KEYS)[number], string]
  Object.defineProperty(pair, 1, { get: () => t(`lib.period.${key}`), enumerable: true })
  return pair
})
export interface Period { key: PresetKey; from?: string; to?: string }
export interface Range { from: string; to: string }

export const iso = (date: Date) => date.toISOString().slice(0, 10)
export const monthOf = (isoDate: string) => isoDate.slice(0, 7)

export function addMonths(isoDate: string, months: number) {
  const date = toDate(isoDate)
  return iso(new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + months, 1)))
}

/** Same day `months` earlier or later, clamped to the target month's length. */
export function shiftMonths(isoDate: string, months: number) {
  const date = toDate(isoDate)
  const target = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + months, 1))
  const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate()
  target.setUTCDate(Math.min(date.getUTCDate(), last))
  return iso(target)
}

function shiftDays(isoDate: string, days: number) {
  const date = toDate(isoDate)
  date.setUTCDate(date.getUTCDate() + days)
  return iso(date)
}

export const dayBefore = (isoDate: string) => shiftDays(isoDate, -1)

/** The equally long stretch right before `range`, for "compared with before" figures. A preset
 * shifts by whole months (so "March to date" meets "February to the same day"); a custom range is
 * counted in days, since shifting its endpoints by the months it touches moves them too far. */
export function previousRange(range: Range, period?: Period): Range {
  if (period?.key === "custom") {
    const days = daysBetween(range.from, range.to) + 1
    const to = dayBefore(range.from)
    return { from: shiftDays(to, 1 - days), to }
  }
  const months = monthsBetween(range.from, range.to).length
  const end = shiftMonths(range.to, -months)
  const limit = dayBefore(range.from)
  return { from: shiftMonths(range.from, -months), to: end < limit ? end : limit }
}

export function monthStart(isoDate: string) {
  return `${isoDate.slice(0, 7)}-01`
}

export function monthEnd(isoDate: string) {
  const date = toDate(isoDate)
  return iso(new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)))
}

export function daysInMonth(month: string) {
  return Number(monthEnd(`${month}-01`).slice(8))
}

/** Every "YYYY-MM" from the month of `from` to the month of `to`, inclusive. */
export function monthsBetween(from: string, to: string) {
  const months: string[] = []
  for (let cursor = monthStart(from); cursor <= to; cursor = addMonths(cursor, 1)) months.push(monthOf(cursor))
  return months
}

export function resolvePeriod(period: Period, earliest: string, latest: string): Range {
  const year = latest.slice(0, 4)
  switch (period.key) {
    case "month": return { from: monthStart(latest), to: latest }
    case "last-month": {
      const start = addMonths(latest, -1)
      return { from: start, to: monthEnd(start) }
    }
    case "3m": case "6m": case "12m": {
      const months = Number(period.key.slice(0, -1))
      return { from: addMonths(latest, 1 - months), to: monthEnd(latest) }
    }
    case "ytd": return { from: `${year}-01-01`, to: latest }
    case "last-year": return { from: `${Number(year) - 1}-01-01`, to: `${Number(year) - 1}-12-31` }
    case "custom": return { from: period.from || earliest, to: period.to || latest }
    default: return { from: earliest, to: latest }
  }
}

export function describeRange(range: Range) {
  return `${formatDate(range.from, "medium")} – ${formatDate(range.to, "medium")}`
}
