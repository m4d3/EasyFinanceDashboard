import type { RecurringSeries, Transaction } from "@/api/generated"
import { daysBetween, toDate } from "./format"
import { iso } from "./period"
import { UPCOMING_DAYS, balanceSeries } from "./stats"

/** The forecast looks as far ahead as the "Coming up" list does: the same 35 days after the newest booking. */
export const FORECAST_DAYS = UPCOMING_DAYS

/** One expected booking: a day the series is due and its typical signed amount. */
export interface ForecastMovement { date: string; amountCents: number; key: string; name: string }

/** The expected balance at the end of a day that has movements. `null` = the starting balance is unknown. */
export interface ForecastDay { date: string; movements: ForecastMovement[]; closeCents: number | null }

export interface Forecast {
  /** The account's newest booked day: the forecast starts after it. `null` when the account has no bookings. */
  asOf: string | null
  /** Last day the forecast covers (`asOf` plus FORECAST_DAYS). */
  until: string | null
  /** The account's booked closing balance on `asOf`; `null` when no balance is known there. */
  startCents: number | null
  /** Every expected movement in date order. Listed even when the balance is unknown. */
  movements: ForecastMovement[]
  /** One row per day with movements, in date order, each with its end-of-day balance. */
  days: ForecastDay[]
  /** The day with the smallest projected close (the earliest on a tie); `null` without a known balance or a movement. */
  lowest: { date: string; closeCents: number } | null
  /** Active payments not projected because they are not in euros. */
  foreignCount: number
  /** Active payments whose expected date has already passed: nothing says when, or whether, they still come. */
  overdueCount: number
}

const addDays = (day: string, days: number) => iso(new Date(toDate(day).getTime() + days * 86_400_000))

/** The days `item` is due in (from, until], the way the detector counts: `next_date`, then the cadence's
 * interval rounded to whole days each time. A date on or before `from` is already booked or overdue. */
function dueDates(item: RecurringSeries, from: string, until: string) {
  const step = Math.max(1, Math.round(item.interval_days))
  const dates: string[] = []
  for (let day = item.next_date; day <= until; day = addDays(day, step)) if (day > from) dates.push(day)
  return dates
}

/** Where one account's balance is expected to go over the next FORECAST_DAYS, from its scheduled payments only.
 * `txs` are that account's bookings and `series` the recurring series the server detected for it (their keys
 * start with the account key, so a series of another account is left out even if one is passed in).
 * Payments are the active, non-ignored series in euros. A report exclusion such as "Card settlement" does not
 * remove one: it is still a movement on this account, and its card's own subscriptions are another account's. */
export function accountForecast(account: string, txs: Transaction[], series: RecurringSeries[]): Forecast {
  const own = txs.filter(tx => tx.account_iban === account)
  const asOf = own.reduce<string | null>((newest, tx) => newest === null || tx.booking_date > newest ? tx.booking_date : newest, null)
  const closing = balanceSeries(own).at(-1)
  const startCents = asOf !== null && closing?.[0] === asOf ? closing[1] : null
  const until = asOf === null ? null : addDays(asOf, FORECAST_DAYS)

  const live = series.filter(item => item.key.startsWith(`${account}|`) && item.active && item.status !== "ignored")
  const euro = live.filter(item => item.currency === "EUR")
  const movements: ForecastMovement[] = []
  let overdueCount = 0
  if (asOf !== null && until !== null) {
    for (const item of euro) {
      if (item.next_date <= asOf) {
        overdueCount += 1
        continue
      }
      for (const date of dueDates(item, asOf, until)) movements.push({ date, amountCents: item.typical_amount_cents, key: item.key, name: item.name })
    }
  }
  movements.sort((a, b) => a.date.localeCompare(b.date) || a.key.localeCompare(b.key))

  const days: ForecastDay[] = []
  let running = startCents
  for (const movement of movements) {
    if (running !== null) running += movement.amountCents
    const last = days.at(-1)
    if (last?.date === movement.date) {
      last.movements.push(movement)
      last.closeCents = running
    } else days.push({ date: movement.date, movements: [movement], closeCents: running })
  }
  const known = days.filter((day): day is ForecastDay & { closeCents: number } => day.closeCents !== null)
  const lowest = known.reduce<{ date: string; closeCents: number } | null>((low, day) =>
    low === null || day.closeCents < low.closeCents ? { date: day.date, closeCents: day.closeCents } : low, null)
  return { asOf, until, startCents, movements, days, lowest, foreignCount: live.length - euro.length, overdueCount }
}

/** Points of the projected step line: the booked close on `asOf`, each day's close, and the last
 * day of the window at the final balance so the line reaches its right edge. Empty when the balance is unknown. */
export function forecastLine(forecast: Forecast): [string, number][] {
  if (forecast.asOf === null || forecast.until === null || forecast.startCents === null) return []
  const points: [string, number][] = [[forecast.asOf, forecast.startCents]]
  for (const day of forecast.days) points.push([day.date, day.closeCents!])
  const end = points.at(-1)![1]
  if (daysBetween(points.at(-1)![0], forecast.until) > 0) points.push([forecast.until, end])
  return points
}
