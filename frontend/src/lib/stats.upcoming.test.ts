import { describe, expect, it } from "vitest"
import type { RecurringSeries } from "@/api/generated"
import { upcomingPayments } from "./stats"

const latest = "2025-06-15"

function due(name: string, next_date: string, fields: Partial<RecurringSeries> = {}): RecurringSeries {
  return {
    key: name, name, purpose: "", cadence: "monthly", interval_days: 30.44, direction: "out", currency: "EUR", count: 6,
    first_date: "2025-01-01", last_date: "2025-05-01", next_date, typical_amount_cents: -1000, last_amount_cents: -1000,
    yearly_amount_cents: -12000, amount_varies: false, price_change_pct: null, active: true, category_id: null,
    status: "auto", transaction_ids: [], ...fields,
  }
}

describe("upcomingPayments", () => {
  const series = [
    due("in 36 days", "2025-07-21"), due("in 35 days", "2025-07-20"), due("tomorrow", "2025-06-16"),
    due("today", "2025-06-15"), due("yesterday", "2025-06-14"), due("long overdue", "2025-04-01"),
    due("ignored", "2025-06-20", { status: "ignored" }), due("ended", "2025-06-20", { active: false }),
  ]

  it("lists active series due from the newest booking day through day 35, in date order", () => {
    expect(upcomingPayments(series, latest).map(item => item.name)).toEqual(["today", "tomorrow", "in 35 days"])
  })

  it("leaves an overdue series to the recurring list, which still shows how late it is", () => {
    expect(upcomingPayments(series, latest).some(item => item.name === "yesterday")).toBe(false)
  })

  it("measures from the newest booking, not from the machine date", () => {
    expect(upcomingPayments([due("later", "2025-06-16")], "2030-01-01")).toEqual([])
  })
})
