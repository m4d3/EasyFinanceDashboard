import { describe, expect, it } from "vitest"
import { UNCATEGORISED, makeLedger, spendingByCategory } from "./stats"
import { spendingTree } from "./spendingTree"
import { booking, category } from "./testing"

const ledger = makeLedger([category(1, "Rent", { group: "Home" }), category(2, "Stamps", { group: "Office" }),
  category(3, "Fees", { group: "Bank" }), category(4, "Fees", { group: "Bank" })])
const spend = (euros: number, category_id: number | null) => booking({ booking_date: "2026-05-02", amount_cents: -euros * 100, category_id })

describe("spending tree", () => {
  it("keeps a 1 euro category among 1,000 euros of spending, at a share of 0.1 %", () => {
    const tree = spendingTree(spendingByCategory([spend(999, 1), spend(1, 2)], ledger))
    const stamps = tree.groups.flatMap(group => group.leaves).find(leaf => leaf.id === 2)!
    expect(stamps.amount).toBe(100)
    expect(stamps.share).toBeCloseTo(0.001, 10)
    expect(tree.total).toBe(100000)
    expect(tree.groups.flatMap(group => group.leaves).reduce((sum, leaf) => sum + leaf.amount, 0)).toBe(100000)
  })

  it("keeps two categories of one name and uncategorised spending apart by id", () => {
    const tree = spendingTree(spendingByCategory([spend(30, 3), spend(20, 4), spend(10, null)], ledger))
    expect(tree.groups.flatMap(group => group.leaves).map(leaf => [leaf.id, leaf.name]))
      .toEqual([[3, "Fees"], [4, "Fees"], [UNCATEGORISED, "Uncategorised"]])
    expect(tree.groups.map(group => [group.group, group.amount])).toEqual([["Bank", 5000], ["Uncategorised", 1000]])
  })

  it("gives a period without spending no rows to divide by its zero total", () => {
    expect(spendingTree([])).toEqual({ total: 0, groups: [] })
    const refunded = spendingTree(spendingByCategory([booking({ booking_date: "2026-05-02", amount_cents: 500, category_id: 1 })], ledger))
    expect(refunded.total).toBe(0)
  })
})
