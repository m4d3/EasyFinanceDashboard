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
})

describe("sortRows", () => {
  it("puts the largest payments first on the first amount click, newest first by default", () => {
    const name = () => ""
    expect(sortRows(all, { sort: "amount" }, name, tx => tx.counterparty)).toEqual([rewe, loose, salary])
    expect(sortRows(all, {}, name, tx => tx.counterparty)).toEqual([loose, rewe, salary])
  })
})
