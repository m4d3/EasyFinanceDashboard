import type { Account } from "@/api/generated"
import { type MessageKey, t } from "@/i18n"
import { locale } from "./language"

// The language setting decides separators (lib/language.ts): Deutsch, or a German Windows left on
// "system", shows "1.234,56 €"; English shows "€1,234.56".

// Building a formatter is the expensive part: 480 heat-table cells took 10 ms (amounts) and 18 ms
// (dates) with a new formatter each, 0.1-0.3 ms with one cached (Node 24, median of 7, 2026-12-02).
// The key carries the locale, so a language switch builds new formatters instead of reusing old ones.
const formatters = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()

function cached<T extends Intl.NumberFormat | Intl.DateTimeFormat>(key: string, make: (tag: string) => T): T {
  const current = locale()
  const localeKey = `${current}|${key}`
  let format = formatters.get(localeKey) as T | undefined
  if (!format) formatters.set(localeKey, format = make(current))
  return format
}

// Intl.NumberFormat throws a RangeError for anything but a well-formed code, and a booking stored
// before imports normalised currencies can hold "€" or free text. Such a value is shown as the plain
// amount followed by the stored text, so no denomination is guessed and the page still renders.
const ISO_CURRENCY = /^[A-Za-z]{3}$/

function unknownCurrencyMoney(cents: number, currency: string, compact: boolean, sign: boolean) {
  const number = cached(`plain|${compact}|${sign}`, tag => new Intl.NumberFormat(tag, {
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: compact ? 1 : 2, minimumFractionDigits: compact ? 0 : 2,
    signDisplay: sign ? "exceptZero" : "auto",
  })).format(cents / 100)
  return `${number} ${currency}`.trim()
}

export function money(cents: number, options: { currency?: string; compact?: boolean; sign?: boolean } = {}) {
  const { currency = "EUR", compact = false, sign = false } = options
  if (!ISO_CURRENCY.test(currency)) return unknownCurrencyMoney(cents, currency, compact, sign)
  return cached(`money|${currency}|${compact}|${sign}`, tag => new Intl.NumberFormat(tag, {
    style: "currency", currency,
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: compact ? 1 : 2, minimumFractionDigits: compact ? 0 : 2,
    signDisplay: sign ? "exceptZero" : "auto",
  })).format(cents / 100)
}

/** A booking's signed amount in the currency it was booked in, so a USD booking never reads as euros. */
export const bookingMoney = (tx: { amount_cents: number; currency: string }) =>
  money(tx.amount_cents, { sign: true, currency: tx.currency })

/** Whole euros, for axis labels and dense tables. */
export function wholeMoney(cents: number, currency = "EUR") {
  return cached(`whole|${currency}`, tag => new Intl.NumberFormat(tag, { style: "currency", currency, maximumFractionDigits: 0 }))
    .format(cents / 100)
}

export function percent(value: number, digits = 0) {
  return cached(`percent|${digits}`, tag => new Intl.NumberFormat(tag, { style: "percent", maximumFractionDigits: digits, signDisplay: "auto" }))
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
  return cached(`date|${style}`, tag => new Intl.DateTimeFormat(tag, { ...dateFormats[style], timeZone: "UTC" })).format(toDate(iso))
}

/** The API's account kinds; a kind added there fails the type check below until it has a name. */
export type AccountKind = Account["kind"]
/**
 * One wording for account kinds across the app. Getters, not stored strings: this object lives for
 * the whole session, so each read must look the name up in the language current at that moment.
 */
export const KIND_NAMES = {
  get checking() { return t("lib.kind.checking") },
  get savings() { return t("lib.kind.savings") },
  get credit_card() { return t("lib.kind.credit_card") },
  get wallet() { return t("lib.kind.wallet") },
} satisfies Record<AccountKind, string>

/**
 * The cadences the recurring detection reports (CADENCES in backend/app/recurring.py), each with its
 * catalog key. The API types `cadence` as a plain string, so this table is the list; a key missing
 * from the catalog fails the type check.
 */
const CADENCE_KEYS = {
  weekly: "lib.cadence.weekly", biweekly: "lib.cadence.biweekly", monthly: "lib.cadence.monthly",
  bimonthly: "lib.cadence.bimonthly", quarterly: "lib.cadence.quarterly", "half-yearly": "lib.cadence.half-yearly",
  yearly: "lib.cadence.yearly",
} as const satisfies Record<string, MessageKey>

/** A recurring payment's cadence in the current language; one this UI does not know shows as sent. */
export const cadenceLabel = (cadence: string) =>
  Object.hasOwn(CADENCE_KEYS, cadence) ? t(CADENCE_KEYS[cadence as keyof typeof CADENCE_KEYS]) : cadence

const HTML_ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }

/** For text that ECharts puts into a tooltip's HTML: category and group names are user-editable. */
export const escapeHtml = (text: string) => text.replace(/[&<>"']/g, char => HTML_ESCAPES[char])

/** The note under any total that leaves out bookings in other currencies; empty when none were left out. */
export function currencyNotice(foreign: Map<string, number>) {
  const count = [...foreign.values()].reduce((sum, value) => sum + value, 0)
  if (!count) return ""
  return t("lib.currencyNotice", { n: count, currencies: [...foreign.keys()].sort().join(", ") })
}

export function daysBetween(fromIso: string, toIso: string) {
  return Math.round((toDate(toIso).getTime() - toDate(fromIso).getTime()) / 86_400_000)
}
