import { describe, expect, it } from "vitest"
import { balanceSeries, periodBalance } from "./stats"
import { booking } from "./testing"

// Friday 2025-03-07 closes at 100 euros; Monday 2025-03-10 deposits 50.
const txs = [
  booking({ booking_date: "2025-03-07", amount_cents: 2000, balance_cents: 10000 }),
  booking({ booking_date: "2025-03-10", amount_cents: 5000, balance_cents: 15000 }),
]
const figures = (from: string, to: string, rows = txs) => periodBalance(balanceSeries(rows), rows, { from, to })

describe("periodBalance", () => {
  it("counts a single day's deposit against the balance before it", () => {
    expect(figures("2025-03-10", "2025-03-10")).toEqual({ closing: 15000, change: 5000 })
  })

  it("does the same for a range that starts on the weekend before the deposit", () => {
    expect(figures("2025-03-08", "2025-03-11")).toEqual({ closing: 15000, change: 5000 })
  })

  it("shows zero change for a period without movement but a carried balance", () => {
    expect(figures("2025-03-11", "2025-03-14")).toEqual({ closing: 15000, change: 0 })
  })

  it("opens a period that reaches the first booking at that day's closing less its movements", () => {
    expect(figures("2025-03-01", "2025-03-10")).toEqual({ closing: 15000, change: 7000 })
  })

  it("reports an unknown opening as no change, not a measured zero", () => {
    const unsettled = [
      booking({ booking_date: "2025-03-01", amount_cents: 1000, balance_cents: 11000 }),
      booking({ booking_date: "2025-03-01", amount_cents: -1000, balance_cents: 10000 }),
      booking({ booking_date: "2025-03-02", amount_cents: 500, balance_cents: 10500 }),
    ]
    expect(figures("2025-03-02", "2025-03-02", unsettled)).toEqual({ closing: 10500, change: null })
  })

  it("has no closing balance before the first booking", () => {
    expect(figures("2025-01-01", "2025-01-31")).toEqual({ closing: undefined, change: null })
  })
})
