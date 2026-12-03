/** Statement check: does opening balance plus every booked movement reach the closing balance a
 * statement states? Pure and read-only, for the bookings of ONE account (the caller narrows them).
 * The opening and the closing are independent evidence, never rebuilt from the amounts being checked:
 * either the balance a bank reported on a booking, or a figure the user types from a statement. */
import type { Transaction } from "@/api/generated"
import { toDate } from "./format"
import { type Range, iso } from "./period"
import { balanceSeries, inEuro } from "./stats"

/** Where a balance came from: a bank-reported one names the day of the booking that carried it. */
export interface Evidence { cents: number; source: "statement" | "bank"; date: string | null }
/** Why a balance cannot be used: no booking carries one, or same-day bookings do not settle which is last. */
export type Gap = "none" | "ambiguous"

export interface StatementInputs { opening?: number | null; closing?: number | null }

export interface StatementCheck {
  opening: Evidence | Gap
  closing: Evidence | Gap
  /** Inclusive dates whose bookings were added: the day after the opening through the closing day. */
  window: Range
  /** Euro bookings in the window, summed in integer cents (transfers and settlements included). */
  movements: number
  count: number
  /** Bookings in another currency inside the window: listed elsewhere, never added in. */
  foreign: number
  /** Opening plus movements; null while an input is missing. */
  computed: number | null
  /** Computed minus statement closing: positive = the bookings reach MORE than the statement says. */
  difference: number | null
}

const nextDay = (day: string) => iso(new Date(toDate(day).getTime() + 86_400_000))

/** The last day up to `limit` (exclusive when `before`) on which a booking carries a bank-reported
 * balance, with that day's settled closing balance; `Gap` when there is none or the day is ambiguous.
 * A closing (`before` false) must also fall on or after `from`, the period's first day. */
function reported(txs: Transaction[], series: [string, number | null][], limit: string, before: boolean, from = ""): Evidence | Gap {
  const days = new Set(txs.filter(tx => inEuro(tx) && tx.balance_cents != null).map(tx => tx.booking_date))
  const day = series.map(([date]) => date).filter(date => days.has(date) && (before ? date < limit : date <= limit)).at(-1)
  // A closing dated before the period starts (and so on or before the opening day) is evidence of
  // an earlier day: reading it as this period's closing would add up an empty window and "match".
  if (day === undefined || (!before && day < from)) return "none"
  const cents = series.find(([date]) => date === day)![1]
  return cents === null ? "ambiguous" : { cents, source: "bank", date: day }
}

export function statementCheck(txs: Transaction[], range: Range, inputs: StatementInputs = {}): StatementCheck {
  const series = balanceSeries(txs)
  const typed = (cents: number): Evidence => ({ cents, source: "statement", date: null })
  const opening = inputs.opening != null ? typed(inputs.opening) : reported(txs, series, range.from, true)
  const closing = inputs.closing != null ? typed(inputs.closing) : reported(txs, series, range.to, false, range.from)
  // A typed figure speaks for the period's own edges; a bank-reported one for the day it was booked.
  const window = {
    from: typeof opening === "object" && opening.date ? nextDay(opening.date) : range.from,
    to: typeof closing === "object" && closing.date ? closing.date : range.to,
  }
  const inWindow = txs.filter(tx => tx.booking_date >= window.from && tx.booking_date <= window.to)
  const euros = inWindow.filter(inEuro)
  const movements = euros.reduce((sum, tx) => sum + tx.amount_cents, 0)
  const known = typeof opening === "object" && typeof closing === "object"
  return {
    opening, closing, window, movements, count: euros.length, foreign: inWindow.length - euros.length,
    computed: known ? opening.cents + movements : null,
    difference: known ? opening.cents + movements - closing.cents : null,
  }
}

/** Euros typed by the user as integer cents; `null` for empty or unreadable text. Accepts "1.360,00",
 * "1,360.00", "1360", "-40,5": the last separator followed by 1-2 digits is the decimal mark. */
export function parseEuroInput(text: string): number | null {
  const clean = text.trim().replace(/[\s€]/g, "")
  const match = /^([+-]?)(\d+(?:[.,]\d{3})*|\d+(?:[.,]\d{3})*[.,]\d{1,2}|\d+)$/.exec(clean)
  if (!match) return null
  const body = match[2]
  const mark = body.search(/[.,]\d{1,2}$/)
  const whole = (mark < 0 ? body : body.slice(0, mark)).replace(/[.,]/g, "")
  const cents = Number(whole) * 100 + (mark < 0 ? 0 : Number(body.slice(mark + 1).padEnd(2, "0")))
  return match[1] === "-" ? -cents : cents
}
