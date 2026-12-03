import { describe, expect, it } from "vitest"
import { makeLedger, monthlyAverage, monthlyFlow } from "./stats"
import { booking } from "./testing"

const ledger = makeLedger([])
const flowsOf = (months: string[]) => monthlyFlow([
  booking({ booking_date: "2025-01-10", amount_cents: -20000 }),
  booking({ booking_date: "2025-02-10", amount_cents: 100000 }), // income only
  booking({ booking_date: "2024-12-31", amount_cents: -999900 }), // outside the months asked for
], ledger, months)

describe("monthlyAverage", () => {
  it("counts an income-only month with zero spending in the divisor", () => {
    expect(monthlyAverage(flowsOf(["2025-01", "2025-02"]))).toEqual({ average: 10000, months: 2 })
  })

  it("restricted to January gives the month's own spending", () => {
    expect(monthlyAverage(flowsOf(["2025-01"]))).toEqual({ average: 20000, months: 1 })
  })

  it("leaves months without any booking out, such as ones after the newest import", () => {
    expect(monthlyAverage(flowsOf(["2025-01", "2025-02", "2025-03", "2025-04"]))).toEqual({ average: 10000, months: 2 })
  })

  it("is zero over zero months for an empty history", () => {
    expect(monthlyAverage(flowsOf(["2026-01", "2026-02"]))).toEqual({ average: 0, months: 0 })
  })
})
