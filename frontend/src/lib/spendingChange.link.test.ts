import { describe, expect, it } from "vitest"
import type { Transaction } from "@/api/generated"
import { applySearch, parseSearch } from "./filters"
import { monthEnd } from "./period"
import { contributingBookings, contributingSearch } from "./spendingChange"
import { UNCATEGORISED, makeLedger, spendingByCategory } from "./stats"
import { booking, category } from "./testing"

const GROCERIES = 1
const TRAVEL = 2
const CARD = 4
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(TRAVEL, "Travel"),
  category(CARD, "Card settlement", { excluded: true })])
const spend = (date: string, euros: number, fields: Partial<Transaction> = {}) =>
  booking({ booking_date: date, amount_cents: -euros * 100, ...fields })

// May holds, per category, euro payments, a refund, a dollar booking and a card settlement; the bookings
// of April and June sit around it, as they do on the Transactions page, which lists every month.
const may = [spend("2026-05-03", 450, { category_id: GROCERIES }), booking({ booking_date: "2026-05-04", amount_cents: 1500, category_id: GROCERIES }),
  spend("2026-05-15", 500, { category_id: GROCERIES, currency: "USD" }), spend("2026-05-28", 1400, { category_id: CARD }),
  spend("2026-05-10", 60, { category_id: TRAVEL }), spend("2026-05-11", 25), booking({ booking_date: "2026-05-12", amount_cents: 900 }),
  spend("2026-05-13", 40, { currency: "USD" })]
const around = [spend("2026-04-30", 70, { category_id: GROCERIES }), spend("2026-06-01", 80, { category_id: GROCERIES }), spend("2026-06-02", 9)]
const page = [...around.slice(0, 1), ...may, ...around.slice(1)]

/** What the Transactions page shows after the link opens: the link's address, parsed as the router does. */
const linked = (id: number) => applySearch(page, parseSearch(JSON.parse(JSON.stringify(contributingSearch(id, "2026-05-01", monthEnd("2026-05-01"))))))

describe("the Transactions link behind a spending figure", () => {
  const ids = spendingByCategory(may, ledger).map(item => item.id)

  it("covers every figure of the month, Uncategorised included", () => {
    expect([...ids].sort()).toEqual([UNCATEGORISED, GROCERIES, TRAVEL].sort())
  })

  it.each([GROCERIES, TRAVEL, UNCATEGORISED])("lists exactly the rows the figure of category %i added up from", id => {
    const rows = contributingBookings(may, ledger, id)
    expect(rows.length).toBeGreaterThan(0)
    expect(linked(id).map(tx => tx.id)).toEqual(rows.map(tx => tx.id))
  })

  it("leaves the dollar booking, the card settlement, the money in and the neighbouring months out", () => {
    const groceries = linked(GROCERIES)
    expect(groceries.map(tx => [tx.amount_cents, tx.currency])).toEqual([[-45000, "EUR"], [1500, "EUR"]])
    expect(linked(UNCATEGORISED).map(tx => [tx.amount_cents, tx.currency])).toEqual([[-2500, "EUR"]])
    expect(ids).not.toContain(CARD)
  })
})
