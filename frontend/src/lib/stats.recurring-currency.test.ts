import { describe, expect, it } from "vitest"
import type { RecurringSeries } from "@/api/generated"
import { makeLedger, recurringSummary } from "./stats"

const ledger = makeLedger([])

function series(fields: Partial<RecurringSeries>): RecurringSeries {
  return {
    key: "n:streamly:out:monthly", name: "Streamly", purpose: "", cadence: "monthly", interval_days: 30.44, direction: "out",
    currency: "EUR", count: 6, first_date: "2025-01-15", last_date: "2025-06-15", next_date: "2025-07-15",
    typical_amount_cents: -700, last_amount_cents: -700, yearly_amount_cents: -8400, amount_varies: false,
    price_change_pct: null, active: true, category_id: null, status: "auto", transaction_ids: [1, 2, 3], ...fields,
  }
}

describe("recurringSummary", () => {
  const usd = series({ key: "n:streamly:out:USD:monthly", currency: "USD", typical_amount_cents: -1200, yearly_amount_cents: -14400 })

  it("adds nothing to the euro fixed costs for a USD-only subscription", () => {
    expect(recurringSummary([usd], ledger)).toEqual({ fixedMonthly: 0, incomeMonthly: 0, count: 0, incomeCount: 0 })
  })

  it("counts only the euro series when a same-payee EUR subscription exists", () => {
    expect(recurringSummary([usd, series({})], ledger)).toEqual({ fixedMonthly: 700, incomeMonthly: 0, count: 1, incomeCount: 0 })
  })

  it("leaves a USD income out of the euro regular income", () => {
    const salary = series({ key: "n:acme:in:USD:monthly", direction: "in", currency: "USD", yearly_amount_cents: 600000 })
    expect(recurringSummary([salary], ledger)).toEqual({ fixedMonthly: 0, incomeMonthly: 0, count: 0, incomeCount: 0 })
  })
})
