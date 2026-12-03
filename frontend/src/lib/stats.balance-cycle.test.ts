import { describe, expect, it } from "vitest"
import { balanceSeries } from "./stats"
import { booking } from "./testing"

// Two bookings on one day that each continue the other's balance: +10 -> 110, -10 -> 100.
const plus = (date: string) => booking({ booking_date: date, amount_cents: 1000, balance_cents: 11000 })
const minus = (date: string) => booking({ booking_date: date, amount_cents: -1000, balance_cents: 10000 })
const prior = booking({ booking_date: "2025-03-01", amount_cents: 500, balance_cents: 10000 })

describe("balanceSeries on a day whose bookings form a cycle", () => {
  it.each([["plus first", [plus, minus]], ["minus first", [minus, plus]]] as const)(
    "closes at the carried 100 euros with a known opening, %s", (_name, order) => {
      const series = balanceSeries([prior, ...order.map(make => make("2025-03-02"))])
      expect(series).toEqual([["2025-03-01", 10000], ["2025-03-02", 10000]])
    })

  it.each([["plus first", [plus, minus]], ["minus first", [minus, plus]]] as const)(
    "is unknown, never zero, without an anchor, %s", (_name, order) => {
      const series = balanceSeries(order.map(make => make("2025-03-01")))
      expect(series).toEqual([["2025-03-01", null]])
    })

  it("still resolves an unambiguous chain without an anchor", () => {
    const series = balanceSeries([
      booking({ booking_date: "2025-03-01", amount_cents: -2000, balance_cents: 5000 }),
      booking({ booking_date: "2025-03-01", amount_cents: -3000, balance_cents: 7000 }),
    ])
    expect(series).toEqual([["2025-03-01", 5000]])
  })

  it("keeps an unknown account out of the sum instead of counting it as zero", () => {
    const other = (date: string, balance: number) =>
      booking({ booking_date: date, amount_cents: 100, balance_cents: balance, account_iban: "DE99" })
    const series = balanceSeries([
      other("2025-03-01", 50000), other("2025-03-02", 50100),
      plus("2025-03-02"), minus("2025-03-02"),
      booking({ booking_date: "2025-03-03", amount_cents: 0, balance_cents: 7000 }),
    ])
    expect(series).toEqual([["2025-03-01", 50000], ["2025-03-02", null], ["2025-03-03", 57100]])
  })
})
