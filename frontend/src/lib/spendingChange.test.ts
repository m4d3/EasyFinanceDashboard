import { describe, expect, it } from "vitest"
import type { Transaction } from "@/api/generated"
import { contributingBookings, monthCoverage, monthOverMonth, spendingChange } from "./spendingChange"
import { UNCATEGORISED, makeLedger } from "./stats"
import { booking, category } from "./testing"

const GROCERIES = 1
const TRAVEL = 2
const BOOKS = 3
const CARD = 4
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(TRAVEL, "Travel"), category(BOOKS, "Books"),
  category(CARD, "Card settlement", { excluded: true })])
const spend = (date: string, euros: number, fields: Partial<Transaction> = {}) =>
  booking({ booking_date: date, amount_cents: -euros * 100, ...fields })

// Changes of +150, -40 and +10 euros; a card settlement and a dollar booking move in both months too.
const april = [spend("2026-04-03", 300, { category_id: GROCERIES }), spend("2026-04-10", 100, { category_id: TRAVEL }),
  spend("2026-04-12", 20, { category_id: BOOKS }), spend("2026-04-28", 900, { category_id: CARD }),
  spend("2026-04-15", 70, { category_id: GROCERIES, currency: "USD" })]
const may = [spend("2026-05-03", 450, { category_id: GROCERIES }), spend("2026-05-10", 60, { category_id: TRAVEL }),
  spend("2026-05-12", 30, { category_id: BOOKS }), spend("2026-05-28", 1400, { category_id: CARD }),
  spend("2026-05-15", 500, { category_id: GROCERIES, currency: "USD" })]

describe("spending change between two months", () => {
  it("adds category changes of +150, -40 and +10 euros up to a net increase of 120 euros", () => {
    const change = spendingChange(april, may, ledger)
    expect(change.rows.map(row => [row.name, row.change])).toEqual([["Groceries", 15000], ["Travel", -4000], ["Books", 1000]])
    expect(change.change).toBe(12000)
    expect(change.change).toBe(change.rows.reduce((sum, row) => sum + row.change, 0))
  })

  it("counts a card settlement and a foreign-currency booking as zero", () => {
    const change = spendingChange(april, may, ledger)
    expect(change.rows.some(row => row.id === CARD)).toBe(false)
    expect([change.before, change.now]).toEqual([42000, 54000])
  })

  it("keeps the card settlement and the foreign booking out of the bookings behind a figure", () => {
    const groceries = contributingBookings(may, ledger, GROCERIES)
    expect(groceries.map(tx => [tx.amount_cents, tx.currency])).toEqual([[-45000, "EUR"]])
    expect(contributingBookings(may, ledger, CARD)).toEqual([])
  })

  it("lists a category spent in one month only, its other month an amount of zero", () => {
    const change = spendingChange([spend("2026-04-02", 25, { category_id: BOOKS })], [spend("2026-05-02", 80, { category_id: TRAVEL })], ledger)
    expect(change.rows.map(row => [row.name, row.before, row.now, row.change]))
      .toEqual([["Travel", 0, 8000, 8000], ["Books", 2500, 0, -2500]])
  })

  it("includes uncategorised spending, counting only its money out", () => {
    const change = spendingChange([spend("2026-04-02", 10)], [spend("2026-05-02", 35), booking({ booking_date: "2026-05-03", amount_cents: 9000 })], ledger)
    expect(change.rows.map(row => [row.id, row.change])).toEqual([[UNCATEGORISED, 2500]])
    expect(contributingBookings([spend("2026-05-02", 35), booking({ booking_date: "2026-05-03", amount_cents: 9000 })], ledger, UNCATEGORISED)
      .map(tx => tx.amount_cents)).toEqual([-3500])
  })

  it("lists a refund among the bookings behind its category, so they add up to the figure shown", () => {
    const month = [spend("2026-05-03", 120, { category_id: GROCERIES }), booking({ booking_date: "2026-05-04", amount_cents: 2000, category_id: GROCERIES })]
    const rows = contributingBookings(month, ledger, GROCERIES)
    expect(-rows.reduce((sum, tx) => sum + tx.amount_cents, 0)).toBe(spendingChange([], month, ledger).now)
  })
})

describe("month over month", () => {
  it("is unavailable without an earlier month or without bookings in it", () => {
    expect(monthOverMonth(may, ledger, null, "2026-05").unavailable).toBe("first")
    expect(monthOverMonth(may, ledger, "2026-04", "2026-05").unavailable).toBe("empty")
  })

  it("compares the month with the calendar month before it", () => {
    const view = monthOverMonth([...april, ...may], ledger, "2026-04", "2026-05")
    expect(view.unavailable).toBeNull()
    if (view.unavailable === null) expect(view.change.change).toBe(12000)
  })
})

describe("month coverage", () => {
  it("marks a month the import starts or ends inside as partial", () => {
    expect(monthCoverage("2026-05", "2026-01-01", "2026-05-14")).toEqual({ from: "2026-05-01", to: "2026-05-14", partial: true })
    expect(monthCoverage("2026-01", "2026-01-09", "2026-05-14")).toEqual({ from: "2026-01-09", to: "2026-01-31", partial: true })
    expect(monthCoverage("2026-04", "2026-01-09", "2026-05-14")).toEqual({ from: "2026-04-01", to: "2026-04-30", partial: false })
  })
})
