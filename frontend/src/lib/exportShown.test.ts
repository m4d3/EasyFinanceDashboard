import { describe, expect, it } from "vitest"
import { applySearch, sortRows } from "./filters"
import { categoryFilter, proposedName, shownIds } from "./exportShown"
import { booking } from "./testing"

const HOME = "DE02120300000000202051"
const OTHER = "DE89370400440532013000"

/** 500 synthetic bookings over two accounts; every second one carries the tag "keep". */
const all = Array.from({ length: 500 }, (_, index) => booking({
  booking_date: `2025-${String(1 + (index % 12)).padStart(2, "0")}-${String(1 + (index % 27)).padStart(2, "0")}`,
  amount_cents: -100 * (index + 1), account_iban: index % 3 === 0 ? OTHER : HOME,
  counterparty: `Payee ${index}`, tags: index % 2 === 0 ? ["keep"] : [],
}))

describe("shownIds", () => {
  it("lists every displayed booking in displayed order, far more than a viewport mounts", () => {
    // The page narrows to the sidebar account first (books.ts), then applies the filter and the sort.
    const scoped = all.filter(tx => tx.account_iban === HOME)
    const rows = sortRows(applySearch(scoped, { tags: ["keep"] }), { sort: "date", order: "asc" }, () => "", tx => tx.counterparty)

    const ids = shownIds(rows)

    const expected = scoped.filter(tx => tx.tags.includes("keep"))
      .sort((a, b) => a.booking_date.localeCompare(b.booking_date) || a.id - b.id).map(tx => tx.id)
    expect(ids).toEqual(expected)
    expect(ids.length).toBeGreaterThan(100)
    expect(ids.some(id => all.find(tx => tx.id === id)!.account_iban === OTHER)).toBe(false)
  })

  it("is empty for an empty result, which the page answers by disabling the button", () => {
    expect(shownIds(applySearch(all, { q: "no such payee" }))).toEqual([])
  })
})

describe("categoryFilter", () => {
  it("passes the page's category filter on, and nothing when the page filters by no category", () => {
    expect(categoryFilter({ categories: [4, -1] })).toEqual({ categories: [4, -1] })
    expect(categoryFilter({ uncategorised: true })).toEqual({ uncategorised: true })
    expect(categoryFilter({ categories: [4], uncategorised: true })).toEqual({ categories: [4], uncategorised: true })
    expect(categoryFilter({})).toEqual({})
  })
})

describe("proposedName", () => {
  it("takes the file name the server proposes and falls back to a fixed one", () => {
    expect(proposedName('attachment; filename="finance-dashboard-results-2026-12-03.csv"')).toBe("finance-dashboard-results-2026-12-03.csv")
    expect(proposedName(null)).toBe("finance-dashboard-results.csv")
  })
})
