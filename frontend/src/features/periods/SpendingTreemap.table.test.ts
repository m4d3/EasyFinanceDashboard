import { describe, expect, it, vi } from "vitest"

// SpendingTreemap.tsx imports the chart builders, and EChart.tsx's theme module reads the colour
// scheme, the stored theme and the root element at load time; Node has no DOM, so answer those first.
vi.hoisted(() => {
  Object.assign(globalThis, {
    window: { matchMedia: () => ({ matches: false, addEventListener: () => {} }) },
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    document: { documentElement: { dataset: {} } },
  })
})

import type { Transaction } from "@/api/generated"
import { treemapOption } from "@/components/charts"
import type { Palette } from "@/components/EChart"
import { contributingBookings } from "@/lib/spendingChange"
import { makeLedger, spendingByCategory } from "@/lib/stats"
import { spendingTree } from "@/lib/spendingTree"
import { booking, category } from "@/lib/testing"
import { tableRows } from "./SpendingTreemap"

const ledger = makeLedger([category(1, "Rent", { group: "Home" }), category(2, "Power", { group: "Home" }),
  category(3, "Stamps", { group: "Office" }), category(9, "Card settlement", { excluded: true })])
const spend = (euros: number, fields: Partial<Transaction>) => booking({ booking_date: "2026-05-02", amount_cents: -euros * 100, ...fields })
const may = [spend(900, { category_id: 1 }), spend(99, { category_id: 2 }), spend(1, { category_id: 3 })]
const colors = new Proxy({}, { get: () => "#123456" }) as Palette

type Node = { value: number; categoryId?: number; children?: Node[] }
const leavesOf = (nodes: Node[]): Node[] => nodes.flatMap(node => node.children ?? [node])

describe("spending table", () => {
  it("reads a 1 euro category among 1,000 euros as €1.00 and 0.1%", () => {
    const row = tableRows(spendingByCategory(may, ledger)).rows.find(item => item.id === 3)!
    expect([row.amount, row.share]).toEqual(["€1.00", "0.1%"])
  })

  it("marks group subtotals apart from their categories", () => {
    const rows = tableRows(spendingByCategory(may, ledger)).rows
    expect(rows.map(row => [row.kind, row.name, row.amount])).toEqual([
      ["group", "Home (group subtotal)", "€999.00"], ["category", "Rent", "€900.00"], ["category", "Power", "€99.00"],
      ["group", "Office (group subtotal)", "€1.00"], ["category", "Stamps", "€1.00"]])
  })

  it("lists the same leaves as the treemap, which sum to the total of 1,000 euros", () => {
    const spending = spendingByCategory(may, ledger)
    const data = (treemapOption(spending, colors) as { series: { data: Node[] }[] }).series[0].data
    const leaves = leavesOf(data)
    expect(leaves.reduce((sum, leaf) => sum + leaf.value, 0)).toBe(100000)
    expect(leaves.map(leaf => leaf.categoryId)).toEqual(spendingTree(spending).groups.flatMap(group => group.leaves.map(leaf => leaf.id)))
    expect(tableRows(spending).total).toBe("€1,000.00")
  })

  it("shows no percentage for a period without spending", () => {
    expect(tableRows([])).toEqual({ rows: [], total: "€0.00", share: "–" })
  })

  it("opens only the period's euro expense bookings of the category", () => {
    // A dollar booking and a card settlement sit beside the category's payment and its refund.
    const period = [spend(10, { category_id: 3 }), spend(40, { category_id: 3, currency: "USD" }), spend(500, { category_id: 9 }),
      booking({ booking_date: "2026-05-03", amount_cents: 400, category_id: 3 })]
    const rows = contributingBookings(period, ledger, 3)
    expect(rows.map(tx => [tx.amount_cents, tx.currency])).toEqual([[-1000, "EUR"], [400, "EUR"]])
    expect(-rows.reduce((sum, tx) => sum + tx.amount_cents, 0)).toBe(spendingByCategory(period, ledger).find(item => item.id === 3)!.amount)
  })
})
