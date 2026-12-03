import { describe, expect, it } from "vitest"
import type { SpendingTarget } from "@/api/generated"
import { centsOf, targetRows } from "./spendingTarget"
import { makeLedger, spendingByCategory } from "./stats"
import { booking, category } from "./testing"

const GROCERIES = 7
const ledger = makeLedger([category(GROCERIES, "Groceries"), category(8, "Card settlement", { excluded: true })])
// 430 euros counted: 450 out, a 20 euro refund back; a card settlement and a dollar booking count zero.
const may = [
  booking({ booking_date: "2026-05-04", amount_cents: -45000, category_id: GROCERIES }),
  booking({ booking_date: "2026-05-09", amount_cents: 2000, category_id: GROCERIES }),
  booking({ booking_date: "2026-05-28", amount_cents: -90000, category_id: 8 }),
  booking({ booking_date: "2026-05-12", amount_cents: -6000, category_id: GROCERIES, currency: "USD" }),
]
const spending = spendingByCategory(may, ledger)
const usual = new Map([[GROCERIES, 41000]])
const target = (month: string, amount_cents: number, category_id = GROCERIES): SpendingTarget => ({ category_id, month, amount_cents })

describe("spending targets", () => {
  it("shows 50 euros over a 380 euro target and 70 euros left of a 500 euro one, with 430 euros spent", () => {
    expect(targetRows([target("2026-05", 38000)], "2026-05", spending, usual, ledger)[0])
      .toMatchObject({ actual: 43000, target: 38000, remaining: -5000 })
    expect(targetRows([target("2026-05", 50000)], "2026-05", spending, usual, ledger)[0].remaining).toBe(7000)
  })

  it("keeps the usual average beside the target as a separate figure", () => {
    expect(targetRows([target("2026-05", 38000)], "2026-05", spending, usual, ledger)[0].usual).toBe(41000)
  })

  it("reads each month's own target", () => {
    const both = [target("2026-04", 20000), target("2026-05", 38000)]
    expect(targetRows(both, "2026-05", spending, usual, ledger).map(row => row.target)).toEqual([38000])
    expect(targetRows(both, "2026-04", [], usual, ledger).map(row => [row.target, row.actual])).toEqual([[20000, 0]])
  })

  it("shows no row once the target is removed, and none for a category that is gone", () => {
    expect(targetRows([], "2026-05", spending, usual, ledger)).toEqual([])
    expect(targetRows([target("2026-05", 38000, 99)], "2026-05", spending, usual, ledger)).toEqual([])
  })

  it("keeps a target of zero apart from no target", () => {
    expect(targetRows([target("2026-05", 0)], "2026-05", spending, usual, ledger)[0]).toMatchObject({ target: 0, remaining: -43000 })
  })
})

describe("target amount entry", () => {
  it("reads euros into cents and refuses what is not an amount of 0 or more", () => {
    expect(centsOf("380")).toBe(38000)
    expect(centsOf("380.5")).toBe(38050)
    expect(centsOf("0")).toBe(0)
    expect([centsOf(""), centsOf("-1"), centsOf("abc")]).toEqual([null, null, null])
  })
})
