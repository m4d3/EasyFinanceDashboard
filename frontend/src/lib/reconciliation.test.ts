/** Owner decision 2026-12-03: refunds are netted everywhere, so the category figures of every page
 * add up to its Spending total. One synthetic month holds each awkward case at once. */
import { describe, expect, it } from "vitest"
import type { Transaction } from "@/api/generated"
import { spendingChange, monthOverMonth } from "./spendingChange"
import { spendingTree } from "./spendingTree"
import { cumulativeSpending, dailySpending, incomeByCategory, makeLedger, monthlyFlow, spendingByCategory, totals } from "./stats"
import { booking, category } from "./testing"

const GROCERIES = 1, TRAVEL = 2, GIFTS = 3, CARD = 4
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(TRAVEL, "Travel"), category(GIFTS, "Gifts"),
  category(CARD, "Card settlement", { excluded: true })])
const at = (day: number, cents: number, fields: Partial<Transaction> = {}) =>
  booking({ booking_date: `2026-05-${String(day).padStart(2, "0")}`, amount_cents: cents, ...fields })

const april = [booking({ booking_date: "2026-04-03", amount_cents: -30000, category_id: GROCERIES }),
  booking({ booking_date: "2026-04-09", amount_cents: -10000, category_id: TRAVEL })]

// Groceries: 450 out, a 20 refund. Travel: 60 out. Gifts: 25 out, a 40 refund (nets +15 in).
// Card settlement 1400 out and a 500 USD booking count zero. Uncategorised: 10 out, 500 in (income).
const may = [
  at(3, -45000, { category_id: GROCERIES }), at(20, 2000, { category_id: GROCERIES }),
  at(10, -6000, { category_id: TRAVEL }),
  at(5, -2500, { category_id: GIFTS }), at(22, 4000, { category_id: GIFTS }),
  at(28, -140000, { category_id: CARD }), at(15, -50000, { category_id: GROCERIES, currency: "USD" }),
  at(6, -1000), at(7, 50000),
]

describe("net refunds", () => {
  const spending = spendingByCategory(may, ledger)
  const sum = spending.reduce((total, item) => total + item.amount, 0)

  it("counts a refund against its category, a net-inflow category as zero spending and as income", () => {
    expect(spending.map(item => [item.name, item.amount])).toEqual([["Groceries", 43000], ["Travel", 6000], ["Uncategorised", 1000]])
    expect(incomeByCategory(may, ledger).map(item => [item.name, item.amount])).toEqual([["Uncategorised", 50000], ["Gifts", 1500]])
  })

  it("makes the Spending total equal the category sum", () => {
    expect(totals(may, ledger).spending).toBe(50000)
    expect(totals(may, ledger).spending).toBe(sum)
  })

  it("keeps income and net in step: net is every counted booking added up", () => {
    const sums = totals(may, ledger)
    expect(sums.income).toBe(51500)
    expect(sums.net).toBe(1500)
    expect(sums.net).toBe(may.filter(tx => tx.currency === "EUR" && tx.category_id !== CARD).reduce((total, tx) => total + tx.amount_cents, 0))
  })

  it("agrees on the monthly bars, the month's change, the treemap and the page's own year view", () => {
    expect(monthlyFlow(may, ledger, ["2026-05"])[0].spending).toBe(sum)
    expect(spendingChange(april, may, ledger).now).toBe(sum)
    expect(spendingTree(spending).total).toBe(sum)
  })

  it("never needs the old 'totals differ' note: the change view and the page total always agree", () => {
    const view = monthOverMonth([...april, ...may], ledger, "2026-04", "2026-05")
    expect(view.unavailable).toBeNull()
    if (view.unavailable !== null) return
    expect(view.change.now).toBe(totals(may, ledger).spending)
    expect(view.change.before).toBe(totals(april, ledger).spending)
  })

  it("lowers the daily and running spending by a refund", () => {
    const refundOnly = may.filter(tx => tx.category_id !== GIFTS)
    expect([...dailySpending(refundOnly, ledger)].find(([day]) => day === "2026-05-20")).toBeUndefined()
    expect(cumulativeSpending(refundOnly, ledger, "2026-05", 31).at(-1)).toBe(totals(refundOnly, ledger).spending)
  })

  it("keeps a categorised salary out of the daily and running spending", () => {
    const SALARY = 5
    const withSalary = makeLedger([category(SALARY, "Salary"), category(GROCERIES, "Groceries")])
    const payMonth = [at(1, 300000, { category_id: SALARY }), at(1, -20000, { category_id: GROCERIES }), at(10, -5000, { category_id: GROCERIES })]
    expect(totals(payMonth, withSalary).spending).toBe(25000)
    expect(dailySpending(payMonth, withSalary).get("2026-05-01")).toBe(20000)
    const running = cumulativeSpending(payMonth, withSalary, "2026-05", 31)
    expect(running[0]).toBe(20000)
    expect(running.at(-1)).toBe(totals(payMonth, withSalary).spending)
  })

  it("lets the whole mixed month's running spending end at its Spending total", () => {
    expect(cumulativeSpending(may, ledger, "2026-05", 31).at(-1)).toBe(totals(may, ledger).spending)
  })
})
