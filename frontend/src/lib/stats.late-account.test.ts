import { describe, expect, it } from "vitest"
import { balanceSeries, periodBalance } from "./stats"
import { booking } from "./testing"

const A = "DE02120300000000202051"
const B = "DE89370400440532013000"

// Account A is exported from January; account B's export starts on 1 March at 5000 euros.
const txs = [
  booking({ account_iban: A, booking_date: "2025-01-10", amount_cents: 1000, balance_cents: 21000 }),
  booking({ account_iban: A, booking_date: "2025-02-10", amount_cents: 1000, balance_cents: 22000 }),
  booking({ account_iban: B, booking_date: "2025-03-01", amount_cents: 100, balance_cents: 500000 }),
]
const series = balanceSeries(txs)
const day = (date: string) => series.find(([d]) => d === date)?.[1]

describe("a balance sum with an account that starts later", () => {
  it("sums only the accounts that have started", () => {
    expect(day("2025-01-10")).toBe(21000)
    expect(day("2025-02-10")).toBe(22000)
    expect(day("2025-03-01")).toBe(522000)
  })

  it("does not report the later account's opening balance as change", () => {
    const { closing, change } = periodBalance(series, txs, { from: "2025-01-01", to: "2025-12-31" })
    expect(closing).toBe(522000)
    expect(change).toBeNull()
  })

  it("measures a period that starts after every account has started", () => {
    const more = [...txs, booking({ account_iban: B, booking_date: "2025-03-05", amount_cents: 700, balance_cents: 500700 })]
    expect(periodBalance(balanceSeries(more), more, { from: "2025-03-02", to: "2025-03-31" })).toEqual({ closing: 522700, change: 700 })
  })
})
