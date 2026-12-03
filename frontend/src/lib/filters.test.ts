import { describe, expect, it } from "vitest"
import { applySearch, parseSearch, sortRows } from "./filters"
import { UNCATEGORISED } from "./stats"
import { booking } from "./testing"

const rewe = booking({ booking_date: "2025-03-02", amount_cents: -1299, counterparty: "REWE Markt GmbH", category_id: 1 })
const salary = booking({ booking_date: "2025-03-01", amount_cents: 320000, counterparty: "Nordlicht Software", tags: ["job"] })
const loose = booking({ booking_date: "2025-03-03", amount_cents: -500, counterparty: "Kiosk" })
const all = [rewe, salary, loose]

describe("applySearch", () => {
  it("needs every word somewhere, in any order, amounts in German or English notation", () => {
    expect(applySearch(all, { q: "12,99 rewe" })).toEqual([rewe])
    expect(applySearch(all, { q: "12.99" })).toEqual([rewe])
    expect(applySearch(all, { q: "rewe kiosk" })).toEqual([])
  })

  it("filters by direction, amount bounds in whole units, tags and uncategorised", () => {
    expect(applySearch(all, { direction: "in" })).toEqual([salary])
    expect(applySearch(all, { min: 10, max: 20 })).toEqual([rewe])
    expect(applySearch(all, { tags: ["job"] })).toEqual([salary])
    expect(applySearch(all, { uncategorised: true })).toEqual([salary, loose])
    expect(applySearch(all, { categories: [UNCATEGORISED] })).toEqual([salary, loose])
  })

  it("keeps only the bookings of the chosen currency", () => {
    const dollars = booking({ booking_date: "2025-03-04", amount_cents: -700, currency: "USD" })
    expect(applySearch([...all, dollars], { currency: "USD" })).toEqual([dollars])
    expect(applySearch([...all, dollars], { currency: "EUR" })).toEqual(all)
  })

  it("narrows to the bookings of one recurring series", () => {
    const series = { key: "n:rewe:out:monthly", status: "auto", transaction_ids: [rewe.id] }
    expect(applySearch(all, { recurring: series.key }, [series as never])).toEqual([rewe])
  })
})

describe("parseSearch", () => {
  it("keeps valid values from the address and drops the rest", () => {
    expect(parseSearch({ q: "rewe", from: "2025-03-01", to: "not a date", categories: ["3", "x"], min: "10", direction: "up",
      uncategorised: "true", sort: "amount", order: "sideways" })).toEqual({
      q: "rewe", from: "2025-03-01", to: undefined, categories: [3], tags: undefined, direction: undefined, min: 10,
      max: undefined, uncategorised: true, recurring: undefined, sort: "amount", order: undefined })
  })

  it("reads a currency code from the address in capitals and drops anything else", () => {
    expect(parseSearch({ currency: "usd" }).currency).toBe("USD")
    expect(parseSearch({ currency: "dollars" }).currency).toBeUndefined()
    expect(parseSearch({ currency: ["EUR"] }).currency).toBeUndefined()
  })
})

describe("sortRows", () => {
  it("puts the largest payments first on the first amount click, newest first by default", () => {
    const name = () => ""
    expect(sortRows(all, { sort: "amount" }, name, tx => tx.counterparty)).toEqual([rewe, loose, salary])
    expect(sortRows(all, {}, name, tx => tx.counterparty)).toEqual([loose, rewe, salary])
  })

  describe("by category", () => {
    const names: Record<number, string> = { 1: "Groceries", 2: "Household", 3: "Fuel" }
    const name = (id: number | null) => (id == null ? "" : names[id])
    const byCategory = (txs: typeof all) => sortRows(txs, { sort: "category", order: "asc" }, name, tx => tx.counterparty).map(tx => tx.id)
    const part = (category_id: number, amount_cents: number) => ({ category_id, amount_cents })
    const base = { booking_date: "2025-03-05", amount_cents: -9000, counterparty: "Kaufhaus", category_id: 1 }
    // The parent's own category (Groceries) is what the old sort read; no report shows it while the booking is split.
    const fuelFirst = booking({ ...base, splits: [part(1, -2500), part(3, -6500)] })
    const householdOnly = booking({ ...base, category_id: 1, splits: [part(2, -9000)] })
    const groceriesThenFuel = booking({ ...base, splits: [part(1, -6500), part(3, -2500)] })
    const plainFuel = booking({ ...base, category_id: 3, amount_cents: -100 })

    it("orders a split booking by its largest part's category, then the next part's", () => {
      expect(byCategory([householdOnly, groceriesThenFuel, fuelFirst, plainFuel]))
        .toEqual([plainFuel.id, fuelFirst.id, groceriesThenFuel.id, householdOnly.id])
    })

    it("puts a split booking after an unsplit one of its largest category, and reverses with the order", () => {
      const plainGroceries = booking({ ...base, amount_cents: -100 })
      expect(byCategory([groceriesThenFuel, plainGroceries])).toEqual([plainGroceries.id, groceriesThenFuel.id])
      const descending = sortRows([plainGroceries, groceriesThenFuel], { sort: "category", order: "desc" }, name, tx => tx.counterparty)
      expect(descending.map(tx => tx.id)).toEqual([groceriesThenFuel.id, plainGroceries.id])
    })
  })
})
