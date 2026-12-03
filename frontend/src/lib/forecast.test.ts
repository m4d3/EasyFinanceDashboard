import { describe, expect, it } from "vitest"
import type { RecurringSeries } from "@/api/generated"
import { FORECAST_DAYS, accountForecast, forecastLine } from "./forecast"
import { booking } from "./testing"

const A = "DE02120300000000202051"
const B = "DE89370400440532013000"
// The newest booking of account A: its closing balance is EUR 500.00 and the forecast starts after it.
const AS_OF = "2026-03-02"
const history = [
  booking({ account_iban: A, booking_date: "2026-02-20", amount_cents: -1000, balance_cents: 51000 }),
  booking({ account_iban: A, booking_date: AS_OF, amount_cents: -1000, balance_cents: 50000 }),
]

function due(key: string, next_date: string, amount: number, fields: Partial<RecurringSeries> = {}): RecurringSeries {
  return {
    key: `${A}|${key}`, name: key, purpose: "", cadence: "weekly", interval_days: 7, direction: amount < 0 ? "out" : "in", currency: "EUR",
    count: 6, first_date: "2025-01-01", last_date: "2026-02-20", next_date, typical_amount_cents: amount, last_amount_cents: amount,
    yearly_amount_cents: amount * 12, amount_varies: false, price_change_pct: null, active: true, category_id: null,
    status: "auto", transaction_ids: [], ...fields,
  }
}
const day = (offset: number) => new Date(Date.UTC(2026, 2, 2 + offset)).toISOString().slice(0, 10)
const monthly = { cadence: "monthly", interval_days: 30.44 }

// EUR 500, a EUR 100 card settlement, two weekly EUR 20 debits, later salary +EUR 300.
const scheduled = [
  due("settlement", day(6), -10000, { ...monthly, category_id: 9 }),
  due("gym", day(22), -2000),
  due("salary", day(33), 30000, monthly),
]

describe("accountForecast", () => {
  it("replays the opening balance through the settlement, both debits and the salary", () => {
    const forecast = accountForecast(A, history, scheduled)
    expect(forecast.asOf).toBe(AS_OF)
    expect(forecast.startCents).toBe(50000)
    expect(forecast.days.map(item => [item.date, item.closeCents])).toEqual([
      [day(6), 40000], [day(22), 38000], [day(29), 36000], [day(33), 66000]])
    expect(forecast.days.find(item => item.date === day(29))?.closeCents).toBe(36000)
    expect(forecast.days.at(-1)?.closeCents).toBe(66000)
    expect(forecast.lowest).toEqual({ date: day(29), closeCents: 36000 })
  })

  it("keeps a settlement in a report-excluded category: it still leaves this account once", () => {
    const forecast = accountForecast(A, history, [due("settlement", day(6), -10000, { ...monthly, category_id: 9 })])
    expect(forecast.movements).toHaveLength(1)
    expect(forecast.days[0].closeCents).toBe(40000)
  })

  it("ignores another account's series, an ignored one and an ended one", () => {
    const noise = [
      { ...due("elsewhere", day(3), -99900), key: `${B}|elsewhere` },
      due("ignored", day(4), -99900, { status: "ignored" }),
      due("ended", day(6), -99900, { active: false }),
    ]
    const forecast = accountForecast(A, history, [...scheduled, ...noise])
    expect(forecast.movements.map(item => item.name)).not.toContain("elsewhere")
    expect(forecast.days.map(item => item.closeCents)).toEqual([40000, 38000, 36000, 66000])
  })

  it("books two movements of one date as one close", () => {
    const forecast = accountForecast(A, history, [due("a", day(4), -3000), due("b", day(4), -2000, { cadence: "monthly", interval_days: 30.44 })])
    expect(forecast.days.slice(0, 1)).toEqual([expect.objectContaining({ date: day(4), closeCents: 45000 })])
    expect(forecast.days[0].movements).toHaveLength(2)
    expect(forecast.days.filter(item => item.date === day(4))).toHaveLength(1)
  })

  it("covers the day after the newest booking through day 35 and nothing before or after", () => {
    const yearly = { cadence: "yearly", interval_days: 365.25 } // one occurrence each: only the endpoints are under test
    const forecast = accountForecast(A, history, [
      due("booked", day(0), -100, yearly), due("first", day(1), -200, yearly),
      due("last", day(FORECAST_DAYS), -400, yearly), due("beyond", day(FORECAST_DAYS + 1), -800, yearly)])
    expect(forecast.movements.map(item => item.name)).toEqual(["first", "last"])
    expect(forecast.until).toBe(day(FORECAST_DAYS))
  })

  it("counts a weekly payment on every due day of the window, once each", () => {
    const forecast = accountForecast(A, history, [due("weekly", day(1), -2000)])
    expect(forecast.movements.map(item => item.date)).toEqual([day(1), day(8), day(15), day(22), day(29)])
  })

  it("leaves an overdue payment out and says how many there are", () => {
    const forecast = accountForecast(A, history, [due("late", day(-3), -2000), due("today", day(0), -500, monthly)])
    expect(forecast.movements).toEqual([])
    expect(forecast.overdueCount).toBe(2)
  })

  it("steps by the cadence's whole days, as the detector does, so a month-end payment drifts the same way", () => {
    // The detector puts a payment booked on 30 April at 30 May, 30 days later, not at the month end.
    const forecast = accountForecast(A, history, [due("rent", "2026-03-30", -50000, { ...monthly, last_date: "2026-02-28" })])
    expect(forecast.movements.map(item => item.date)).toEqual(["2026-03-30"])
    const earlier = accountForecast(A, history, [due("rent", "2026-03-03", -50000, monthly)])
    expect(earlier.movements.map(item => item.date)).toEqual(["2026-03-03", "2026-04-02"])
  })

  it("names a payment in another currency instead of adding it", () => {
    const forecast = accountForecast(A, history, [due("usd", day(3), -5000, { currency: "USD" })])
    expect(forecast.movements).toEqual([])
    expect(forecast.foreignCount).toBe(1)
  })

  it("starts from the newest booking day, not from the booking with a balance on an earlier day", () => {
    const later = [...history, booking({ account_iban: A, booking_date: "2026-03-03", amount_cents: -500 })]
    const forecast = accountForecast(A, later, [due("x", day(4), -100, monthly)])
    expect(forecast.asOf).toBe("2026-03-03")
    expect(forecast.startCents).toBe(49500)
    expect(forecast.days[0].closeCents).toBe(49400)
  })

  it("has no numbers, but still lists the movements, when the balance is unknown", () => {
    const noBalance = history.map(tx => ({ ...tx, balance_cents: null }))
    const forecast = accountForecast(A, noBalance, scheduled)
    expect(forecast.startCents).toBeNull()
    expect(forecast.days.every(item => item.closeCents === null)).toBe(true)
    expect(forecast.lowest).toBeNull()
    expect(forecast.movements).toHaveLength(4)
    expect(forecastLine(forecast)).toEqual([])
  })

  it("is empty for an account without bookings", () => {
    const forecast = accountForecast(A, [], scheduled)
    expect(forecast).toMatchObject({ asOf: null, startCents: null, movements: [], lowest: null })
  })
})

describe("forecastLine", () => {
  it("runs from the booked close through each day's close to the last day of the window", () => {
    expect(forecastLine(accountForecast(A, history, scheduled))).toEqual([
      [AS_OF, 50000], [day(6), 40000], [day(22), 38000], [day(29), 36000], [day(33), 66000], [day(FORECAST_DAYS), 66000]])
  })
})
