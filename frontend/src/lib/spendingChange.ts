/** What moved spending from one month to the next, per category, and the bookings behind each figure.
 * Category spending follows `spendingByCategory`, which adds up to the Spending total: refunds lower their category, excluded categories
 * (card settlement, own transfers) and bookings in other currencies count zero. Amounts in cents. */
import type { Transaction } from "@/api/generated"
import type { TxSearch } from "./filters"
import { monthEnd, monthOf } from "./period"
import { categoryPieces } from "./split"
import { type Ledger, UNCATEGORISED, bucketOf, counted, spendingByCategory } from "./stats"

export interface CategoryChange {
  id: number; name: string; color: string
  /** Spending in the earlier and the later month, and the signed difference later minus earlier. */
  before: number; now: number; change: number
}

export interface SpendingChange {
  /** Every category that moved, largest absolute change first; one spent in only one month included. */
  rows: CategoryChange[]
  before: number; now: number
  /** Equals the sum of every row's change: nothing is dropped between the rows and the total. */
  change: number
}

export function spendingChange(previous: Transaction[], current: Transaction[], ledger: Ledger): SpendingChange {
  const before = spendingByCategory(previous, ledger)
  const now = spendingByCategory(current, ledger)
  const earlier = new Map(before.map(item => [item.id, item.amount]))
  const later = new Map(now.map(item => [item.id, item.amount]))
  // The later month's entry first, so a category reads as it does on the rest of the page.
  const categories = new Map([...before, ...now].map(item => [item.id, item]))
  const rows = [...categories.values()].map(({ id, name, color }) => {
    const was = earlier.get(id) ?? 0
    const is = later.get(id) ?? 0
    return { id, name, color, before: was, now: is, change: is - was }
  }).filter(row => row.change !== 0)
    .sort((a, b) => Math.abs(b.change) - Math.abs(a.change) || a.name.localeCompare(b.name))
  const sum = (items: { amount: number }[]) => items.reduce((total, item) => total + item.amount, 0)
  return { rows, before: sum(before), now: sum(now), change: sum(now) - sum(before) }
}

/** `month` against the calendar month before it, from the bookings of both. Unavailable, with the
 * reason, when no earlier month is imported or the earlier one holds no booking: a month without
 * data is unknown, never a zero to compare against. */
export function monthOverMonth(txs: Transaction[], ledger: Ledger, previous: string | null, month: string) {
  if (!previous) return { unavailable: "first" as const }
  const before = txs.filter(tx => monthOf(tx.booking_date) === previous)
  if (!before.length) return { unavailable: "empty" as const }
  const now = txs.filter(tx => monthOf(tx.booking_date) === month)
  return { unavailable: null, before, now, change: spendingChange(before, now, ledger) }
}

/** The bookings whose sum is a category's spending in `txs`: its counted bookings, refunds included,
 * and for Uncategorised only the money out (as `spendingByCategory` counts it). None when the
 * category netted money in, because its spending then reads zero. A split booking appears as its piece
 * in the category (`categoryPieces`), carrying the part's amount. */
export function contributingBookings(txs: Transaction[], ledger: Ledger, id: number): Transaction[] {
  const rows = categoryPieces(txs).filter(tx => counted(tx, ledger) && bucketOf(tx, ledger) === id
    && (id !== UNCATEGORISED || tx.amount_cents < 0))
  return rows.reduce((sum, tx) => sum + tx.amount_cents, 0) < 0 ? rows : []
}

/** The Transactions filter that lists `contributingBookings` of a category over `from`..`to`: euro bookings
 * only (a foreign one never counts), the category's refunds included, so for a category no direction;
 * Uncategorised counts only money out. Excluded categories never reach a figure, so need no case. The
 * account is the sidebar's, which the page shares. */
export function contributingSearch(id: number, from: string, to: string): TxSearch {
  const where = { from, to, currency: "EUR" }
  return id === UNCATEGORISED ? { ...where, uncategorised: true, direction: "out" } : { ...where, categories: [id] }
}

/** The days of `month` the imported bookings cover; `partial` when the import starts or ends inside it. */
export function monthCoverage(month: string, earliest: string, latest: string) {
  const first = `${month}-01`
  const last = monthEnd(first)
  const from = earliest > first ? earliest : first
  const to = latest < last ? latest : last
  return { from, to, partial: from !== first || to !== last }
}
