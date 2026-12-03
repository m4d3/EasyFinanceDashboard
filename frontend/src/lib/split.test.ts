import { describe, expect, it } from "vitest"
import { contributingBookings } from "./spendingChange"
import { applySearch, matchedCents } from "./filters"
import { buildInsights } from "./insights"
import { categoryPieces, isUncategorised, rulePeers } from "./split"
import {
  balanceSeries, categoryMonthMatrix, counted, dailySpending, largestExpenses, makeLedger, payeeTotals, periodBalance, spendingByCategory,
  topPayees, totals,
} from "./stats"
import { booking, category } from "./testing"

// The acceptance fixture of split bookings: a EUR 90.00 debit split into
// 65.00 groceries and 25.00 household, the account's balance before and after it known. Synthetic.
const GROCERIES = 1
const HOUSEHOLD = 2
const SAVINGS = 3
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(HOUSEHOLD, "Household"), category(SAVINGS, "Savings", { excluded: true })])
const salary = booking({ booking_date: "2026-11-01", amount_cents: 100_000, balance_cents: 100_000, counterparty: "Employer" })
const purchase = booking({ booking_date: "2026-11-03", amount_cents: -9000, balance_cents: 91_000, counterparty: "Kaufhaus Nord", category_id: GROCERIES })
const split = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: HOUSEHOLD, amount_cents: -2500 }] }
const byCategory = (txs: typeof purchase[]) => Object.fromEntries(spendingByCategory(txs, ledger).map(item => [item.id, item.amount]))

describe("a EUR 90 debit split 65/25", () => {
  it("moves the category totals from 90/0 to 65/25 and keeps Spending at 90 (the before/after fixture)", () => {
    expect(byCategory([salary, purchase])).toEqual({ [GROCERIES]: 9000 })
    expect(byCategory([salary, split])).toEqual({ [GROCERIES]: 6500, [HOUSEHOLD]: 2500 })
    expect(totals([salary, purchase], ledger).spending).toBe(9000)
    expect(totals([salary, split], ledger).spending).toBe(9000)
    expect(totals([salary, split], ledger).count).toBe(2)
  })

  it("keeps the account movement at -90 once, whatever the parts", () => {
    const series = balanceSeries([split, salary])
    expect(series).toEqual([["2026-11-01", 100_000], ["2026-11-03", 91_000]])
    expect(periodBalance(series, [split, salary], { from: "2026-11-02", to: "2026-11-30" }).change).toBe(-9000)
  })

  it("reads the parts in the month matrix, the daily and the per-payee figures", () => {
    const matrix = categoryMonthMatrix([split], ledger, ["2026-11"])
    expect(matrix.map(row => [row.category.id, row.total])).toEqual([[GROCERIES, 6500], [HOUSEHOLD, 2500]])
    expect([...dailySpending([split], ledger)]).toEqual([["2026-11-03", 9000]])
    expect(topPayees([split], ledger)).toEqual([{ name: "Kaufhaus Nord", amount: 9000, count: 1 }])
  })

  it("lists the booking under each category with the part's amount", () => {
    expect(contributingBookings([split], ledger, HOUSEHOLD).map(tx => [tx.id, tx.amount_cents])).toEqual([[split.id, -2500]])
    expect(contributingBookings([split], ledger, GROCERIES).map(tx => [tx.id, tx.amount_cents])).toEqual([[split.id, -6500]])
  })
})

describe("a part in an excluded category", () => {
  const toSavings = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: SAVINGS, amount_cents: -2500 }] }

  it("counts in no spending figure while the booking itself still counts", () => {
    expect(byCategory([toSavings])).toEqual({ [GROCERIES]: 6500 })
    expect(totals([toSavings], ledger).spending).toBe(6500)
    expect([...dailySpending([toSavings], ledger)]).toEqual([["2026-11-03", 6500]])
    expect(topPayees([toSavings], ledger)[0].amount).toBe(6500)
    expect(counted(toSavings, ledger)).toBe(true)
  })

  it("leaves a booking wholly in excluded parts uncounted, though its own category counts", () => {
    const allSaved = { ...purchase, splits: [{ category_id: SAVINGS, amount_cents: -9000 + 1 }, { category_id: SAVINGS, amount_cents: -1 }] }
    expect(counted(allSaved, ledger)).toBe(false)
    expect(totals([allSaved], ledger).spending).toBe(0)
  })
})

describe("the Transactions filter", () => {
  it("finds a split booking by any part and says how much of it matched", () => {
    expect(applySearch([split, salary], { categories: [HOUSEHOLD] })).toEqual([split])
    expect(matchedCents(split, { categories: [HOUSEHOLD] })).toBe(-2500)
    expect(matchedCents(split, { categories: [HOUSEHOLD, GROCERIES] })).toBe(-9000)
    expect(matchedCents(split, {})).toBe(-9000)
  })

  it("lists a split booking as uncategorised only for a part whose category is gone", () => {
    expect(applySearch([split], { uncategorised: true })).toEqual([])
    const orphaned = { ...split, splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: null, amount_cents: -2500 }] }
    expect(applySearch([orphaned], { uncategorised: true })).toEqual([orphaned])
    expect(matchedCents(orphaned, { uncategorised: true })).toBe(-2500)
  })
})

describe("categoryPieces", () => {
  it("returns the very list when nothing is split, and one piece per category otherwise", () => {
    const plain = [salary, purchase]
    expect(categoryPieces(plain)).toBe(plain)
    const twice = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -4000 }, { category_id: GROCERIES, amount_cents: -5000 }] }
    expect(categoryPieces([twice]).map(tx => [tx.category_id, tx.amount_cents])).toEqual([[GROCERIES, -9000]])
  })
})

describe("largest expenses and frequent payees read the parts", () => {
  const range = { from: "2026-11-01", to: "2026-11-30" }
  // EUR 90 at Kaufhaus Nord: 65 groceries, 25 savings (excluded). A separate EUR 40 purchase sits between the parts.
  const toSavings = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: SAVINGS, amount_cents: -2500 }] }
  const fuel = booking({ booking_date: "2026-11-05", amount_cents: -4000, counterparty: "Tankstelle", category_id: HOUSEHOLD })
  const largest = (txs: typeof purchase[]) => buildInsights(txs, range, ledger, []).find(item => item.title.startsWith("Largest"))

  it("ranks a split booking's part by its own amount and category, an excluded part dropping out", () => {
    expect(largestExpenses([toSavings, fuel], ledger, 8).map(tx => [tx.category_id, tx.amount_cents])).toEqual([[GROCERIES, -6500], [HOUSEHOLD, -4000]])
    // 90 whole would outrank 40; the 65 part still does, but a 50/40 split no longer beats the 60 purchase.
    const even = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -5000 }, { category_id: HOUSEHOLD, amount_cents: -4000 }] }
    const sixty = booking({ booking_date: "2026-11-06", amount_cents: -6000, counterparty: "Elektro", category_id: HOUSEHOLD })
    expect(largestExpenses([even, sixty], ledger, 1).map(tx => tx.counterparty)).toEqual(["Elektro"])
    const inSavings = { ...purchase, splits: [{ category_id: SAVINGS, amount_cents: -8000 }, { category_id: GROCERIES, amount_cents: -1000 }] }
    expect(largestExpenses([inSavings, fuel], ledger, 8).map(tx => tx.amount_cents)).toEqual([-4000, -1000])
  })

  it("names the part in the largest-expense insight, not the whole booking", () => {
    const even = { ...purchase, splits: [{ category_id: GROCERIES, amount_cents: -5000 }, { category_id: HOUSEHOLD, amount_cents: -4000 }] }
    const sixty = booking({ booking_date: "2026-11-06", amount_cents: -6000, counterparty: "Elektro", category_id: HOUSEHOLD })
    expect(largest([even, sixty])?.title).toContain("Elektro")
    expect(largest([toSavings])?.title).toContain("65.00")
  })

  it("counts a payee's bookings and amount over counted parts only", () => {
    const savedOnly = { ...purchase, splits: [{ category_id: SAVINGS, amount_cents: -9000 }] }
    const rows = [toSavings, toSavings, toSavings, toSavings, savedOnly].map((tx, index) => ({ ...tx, id: 900 + index }))
    expect(payeeTotals(rows, ledger)).toEqual([{ name: "Kaufhaus Nord", amount: 26_000, count: 4 }])
    const insight = buildInsights([...rows, { ...rows[0], id: -1 }], range, ledger, []).find(item => item.title.startsWith("Most visits"))
    // Five counted bookings of 65.00 each: the excluded 25.00 parts and the all-savings booking add nothing.
    expect(insight?.title).toContain("5 times")
    expect(insight?.detail).toContain("325.00")
    expect(insight?.detail).toContain("65.00 on average")
  })
})

describe("the 'others differ, apply as rule' offer", () => {
  const same = (fields: Partial<typeof purchase>) => booking({ booking_date: "2026-11-09", amount_cents: -1000, counterparty: "Kaufhaus Nord", ...fields })

  it("counts the payee's other bookings in another category, but never a split one", () => {
    const open = same({ category_id: null })
    const otherCategory = same({ category_id: HOUSEHOLD })
    const alreadyThere = same({ category_id: GROCERIES })
    const elsewhere = same({ counterparty: "Tankstelle", category_id: null })
    const all = [purchase, open, otherCategory, alreadyThere, elsewhere, split]
    expect(rulePeers(all, "Kaufhaus Nord", [purchase.id], GROCERIES).map(tx => tx.id)).toEqual([open.id, otherCategory.id])
    // The split booking differs from GROCERIES on its parent too, yet no rule can change it.
    expect(rulePeers([split, { ...split, id: 999, category_id: HOUSEHOLD }], "Kaufhaus Nord", [], GROCERIES)).toEqual([])
  })
})

describe("a split booking counted as uncategorised", () => {
  const range = { from: "2026-11-01", to: "2026-11-30" }
  // A deleted category leaves its part null (backend ON DELETE SET NULL).
  const orphaned = { ...purchase, category_id: null, splits: [{ category_id: GROCERIES, amount_cents: -6500 }, { category_id: null, amount_cents: -2500 }] }
  const splitFromOpen = { ...split, category_id: null } // an open booking, split into two categorised parts

  it("is open by its parts alone, never by the parent's own category", () => {
    expect(isUncategorised(splitFromOpen)).toBe(false)
    expect(isUncategorised({ ...purchase, category_id: null })).toBe(true)
    expect(isUncategorised(orphaned)).toBe(true)
    expect(isUncategorised({ ...orphaned, category_id: GROCERIES })).toBe(true)
  })

  it("makes the badge count, the insight and the filtered list agree", () => {
    const all = [salary, splitFromOpen, orphaned]
    const listed = applySearch(all, { uncategorised: true })
    const insight = buildInsights(all, range, ledger, []).find(item => item.search?.uncategorised)
    expect(listed).toEqual([salary, orphaned])
    expect(all.filter(isUncategorised).length).toBe(listed.length)
    expect(insight?.title).toContain(String(listed.length))
    expect(buildInsights([splitFromOpen], range, ledger, []).some(item => item.search?.uncategorised)).toBe(false)
  })
})
