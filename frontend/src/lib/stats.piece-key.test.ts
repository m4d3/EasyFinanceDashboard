import { describe, expect, it } from "vitest"
import { largestExpenses, makeLedger, pieceKey } from "./stats"
import { booking, category } from "./testing"

// Synthetic: one EUR 90 debit split 65/25 over two categories, a third part left uncategorised, and a plain purchase.
const GROCERIES = 1
const HOUSEHOLD = 2
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(HOUSEHOLD, "Household")])
const split = {
  ...booking({ booking_date: "2026-11-03", amount_cents: -10_000, counterparty: "Kaufhaus Nord", category_id: GROCERIES }),
  splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: HOUSEHOLD, amount_cents: -2500 },
    { category_id: null, amount_cents: -1000 }],
}
const fuel = booking({ booking_date: "2026-11-05", amount_cents: -4000, counterparty: "Tankstelle", category_id: HOUSEHOLD })

describe("the Largest payments list's keys", () => {
  it("tell a split booking's pieces apart, so no two entries share a key", () => {
    const largest = largestExpenses([split, fuel], ledger, 8)
    expect(largest.filter(tx => tx.id === split.id)).toHaveLength(3)  // the premise: three pieces, one id
    const keys = largest.map(pieceKey)
    expect(new Set(keys).size).toBe(largest.length)
  })
})
