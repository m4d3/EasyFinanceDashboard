import type { Account } from "@/api/generated"

// The system locale decides separators: a German Windows shows "1.234,56 €".
const locale = typeof navigator === "undefined" ? "de-DE" : navigator.language || "de-DE"

// Building a formatter is the expensive part: 480 heat-table cells took 10 ms (amounts) and 18 ms
// (dates) with a new formatter each, 0.1-0.3 ms with one cached (Node 24, median of 7, 2026-12-02).
const formatters = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()

function cached<T extends Intl.NumberFormat | Intl.DateTimeFormat>(key: string, make: () => T): T {
  let format = formatters.get(key) as T | undefined
  if (!format) formatters.set(key, format = make())
  return format
}

export function money(cents: number, options: { currency?: string; compact?: boolean; sign?: boolean } = {}) {
  const { currency = "EUR", compact = false, sign = false } = options
  return cached(`money|${currency}|${compact}|${sign}`, () => new Intl.NumberFormat(locale, {
    style: "currency", currency,
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: compact ? 1 : 2, minimumFractionDigits: compact ? 0 : 2,
    signDisplay: sign ? "exceptZero" : "auto",
  })).format(cents / 100)
}

/** Whole euros, for axis labels and dense tables. */
export function wholeMoney(cents: number, currency = "EUR") {
  return cached(`whole|${currency}`, () => new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 }))
    .format(cents / 100)
}

export function percent(value: number, digits = 0) {
  return cached(`percent|${digits}`, () => new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: digits, signDisplay: "auto" }))
    .format(value)
}

// ISO dates are calendar days, so they are formatted in UTC to never shift by a time zone.
export function toDate(iso: string) {
  const [year, month, day] = iso.split("-").map(Number)
  return new Date(Date.UTC(year, (month || 1) - 1, day || 1))
}

const dateFormats = {
  short: { day: "2-digit", month: "2-digit", year: "numeric" },
  day: { day: "numeric", month: "short" },
  medium: { day: "numeric", month: "short", year: "numeric" },
  month: { month: "short", year: "2-digit" },
  monthLong: { month: "long", year: "numeric" },
  monthName: { month: "short" },
  weekday: { weekday: "short", day: "numeric", month: "short" },
} satisfies Record<string, Intl.DateTimeFormatOptions>

export function formatDate(iso: string, style: keyof typeof dateFormats = "short") {
  return cached(`date|${style}`, () => new Intl.DateTimeFormat(locale, { ...dateFormats[style], timeZone: "UTC" })).format(toDate(iso))
}

/** The API's account kinds; a kind added there fails the type check below until it has a name. */
export type AccountKind = Account["kind"]
/** One wording for account kinds across the app. */
export const KIND_NAMES = { checking: "Checking", savings: "Savings", credit_card: "Credit card", wallet: "Wallet" } as const satisfies Record<AccountKind, string>

export function plural(count: number, one: string, many = `${one}s`) {
  return `${count.toLocaleString(locale)} ${count === 1 ? one : many}`
}

const HTML_ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }

/** For text that ECharts puts into a tooltip's HTML: category and group names are user-editable. */
export const escapeHtml = (text: string) => text.replace(/[&<>"']/g, char => HTML_ESCAPES[char])

/** The note under any total that leaves out bookings in other currencies; empty when none were left out. */
export function currencyNotice(foreign: Map<string, number>) {
  const count = [...foreign.values()].reduce((sum, value) => sum + value, 0)
  if (!count) return ""
  return `${plural(count, "booking")} in ${[...foreign.keys()].sort().join(", ")} ${count === 1 ? "is" : "are"} not included in these totals.`
}

export function daysBetween(fromIso: string, toIso: string) {
  return Math.round((toDate(toIso).getTime() - toDate(fromIso).getTime()) / 86_400_000)
}
