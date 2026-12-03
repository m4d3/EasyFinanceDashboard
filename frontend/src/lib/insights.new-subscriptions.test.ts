import { describe, expect, it } from "vitest"
import type { RecurringSeries } from "@/api/generated"
import { buildInsights } from "./insights"
import { makeLedger } from "./stats"

const ledger = makeLedger([])
const series = (name: string, first_date: string, fields: Partial<RecurringSeries> = {}): RecurringSeries => ({
  key: name, name, purpose: "", cadence: "monthly", interval_days: 30, direction: "out", count: 3,
  first_date, last_date: "2025-03-01", next_date: "2025-04-01", typical_amount_cents: -999, last_amount_cents: -999,
  yearly_amount_cents: -11988, amount_varies: false, price_change_pct: null, active: true, category_id: null,
  status: "auto", currency: "EUR", transaction_ids: [], ...fields,
})
const started = [
  series("Dec 31", "2024-12-31"), series("Jan 1", "2025-01-01"), series("Jan 31", "2025-01-31"), series("Nov 1", "2025-11-01"),
]
const newPayments = (from: string, to: string) =>
  buildInsights([], { from, to }, ledger, started).find(item => item.title.includes("new recurring payment"))

describe("the new-recurring-payment insight", () => {
  it("lists only series that started inside the selected period", () => {
    const insight = newPayments("2025-01-01", "2025-01-31")
    expect(insight?.title).toBe("2 new recurring payments started")
    expect(insight?.detail).toContain("Jan 1")
    expect(insight?.detail).toContain("Jan 31")
    expect(insight?.detail).not.toContain("Nov 1")
    expect(insight?.detail).not.toContain("Dec 31")
  })

  it("lists the November series when November is selected", () => {
    const insight = newPayments("2025-11-01", "2025-11-30")
    expect(insight?.title).toBe("1 new recurring payment started")
    expect(insight?.detail).toContain("Nov 1")
  })

  it("is left out when no series started in the period", () => {
    expect(newPayments("2025-06-01", "2025-06-30")).toBeUndefined()
  })
})
