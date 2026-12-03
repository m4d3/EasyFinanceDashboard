import { describe, expect, it } from "vitest"
import { money } from "./format"
import { buildInsights } from "./insights"
import { previousRange } from "./period"
import { inRange, makeLedger, totals } from "./stats"
import { booking } from "./testing"

const custom = { key: "custom" } as const

describe("previousRange for a custom period", () => {
  it("compares March 31 to April 1 with March 29 and 30", () => {
    expect(previousRange({ from: "2025-03-31", to: "2025-04-01" }, custom)).toEqual({ from: "2025-03-29", to: "2025-03-30" })
  })

  it("compares one day with the day before", () => {
    expect(previousRange({ from: "2025-03-10", to: "2025-03-10" }, custom)).toEqual({ from: "2025-03-09", to: "2025-03-09" })
  })

  it("counts a leap day", () => {
    expect(previousRange({ from: "2024-02-29", to: "2024-03-01" }, custom)).toEqual({ from: "2024-02-27", to: "2024-02-28" })
  })

  it("keeps the month-based comparison for presets", () => {
    expect(previousRange({ from: "2025-03-01", to: "2025-03-18" }, { key: "month" })).toEqual({ from: "2025-02-01", to: "2025-02-18" })
  })
})

describe("insights and KPI cards compare with the same custom interval", () => {
  const ledger = makeLedger([])
  const rows = [
    booking({ booking_date: "2025-03-29", amount_cents: -10000 }),
    booking({ booking_date: "2025-01-31", amount_cents: -90000 }), // where the old month shift landed
    booking({ booking_date: "2025-03-31", amount_cents: -30000 }),
  ]
  const range = { from: "2025-03-31", to: "2025-04-01" }

  it("uses the same bookings", () => {
    const previous = previousRange(range, custom)
    expect(totals(inRange(rows, previous), ledger).spending).toBe(10000)
    const insights = buildInsights(rows, range, ledger, [], previous)
    expect(insights.find(item => item.title.startsWith("Spending"))?.detail).toContain(`${money(30000)} now against ${money(10000)} from`)
  })
})
