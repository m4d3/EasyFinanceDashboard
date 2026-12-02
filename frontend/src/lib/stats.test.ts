import { describe, expect, it } from "vitest"
import { currencyNotice } from "./format"
import { balanceSeries, byGroup, cumulativeSpending, foreignCurrencies, makeLedger, spendingByCategory, totals, UNCATEGORISED } from "./stats"
import { booking, category } from "./testing"

const groceries = category(1, "Groceries")
const transfers = category(2, "Internal transfer", { excluded: true })
const ledger = makeLedger([groceries, transfers])

describe("totals", () => {
  it("leaves excluded categories out of income and spending", () => {
    const sums = totals([
      booking({ booking_date: "2025-03-01", amount_cents: 300000 }),
      booking({ booking_date: "2025-03-02", amount_cents: -5000, category_id: groceries.id }),
      booking({ booking_date: "2025-03-03", amount_cents: -100000, category_id: transfers.id }),
    ], ledger)
    expect(sums).toEqual({ income: 300000, spending: 5000, net: 295000, savingsRate: 295000 / 300000, count: 2 })
  })
})

describe("spendingByCategory", () => {
  it("lets a refund reduce its own category, but not uncategorised spending", () => {
    const spending = spendingByCategory([
      booking({ booking_date: "2025-03-01", amount_cents: -8000, category_id: groceries.id }),
      booking({ booking_date: "2025-03-05", amount_cents: 2000, category_id: groceries.id }),
      booking({ booking_date: "2025-03-06", amount_cents: -1000 }),
      booking({ booking_date: "2025-03-07", amount_cents: 50000 }),
    ], ledger)
    expect(spending.map(item => [item.id, item.amount])).toEqual([[groceries.id, 6000], [UNCATEGORISED, 1000]])
  })
})

describe("byGroup", () => {
  it("sums groups largest first and keeps each group's categories in their given order", () => {
    const amount = (id: number, group: string, cents: number) =>
      ({ id, name: `c${id}`, color: `#00000${id}`, group, amount: cents, count: 1, share: 0 })
    const groups = byGroup([amount(1, "Daily", 500), amount(2, "Fixed", 400), amount(3, "Fixed", 300)])
    expect(groups.map(group => [group.group, group.amount, group.categories.map(item => item.id)]))
      .toEqual([["Fixed", 700, [2, 3]], ["Daily", 500, [1]]])
  })
})

describe("cumulativeSpending", () => {
  const october = [
    booking({ booking_date: "2025-10-01", amount_cents: -1000 }),
    booking({ booking_date: "2025-10-31", amount_cents: -500 }),
  ]

  it("runs a total through the month", () => {
    const line = cumulativeSpending(october, ledger, "2025-10", 31)
    expect([line[0], line[29], line[30], line.length]).toEqual([1000, 1000, 1500, 31])
  })

  it("folds a longer month's last days into a shorter month's axis", () => {
    // October drawn against a 30-day November: day 31 must neither vanish nor turn into NaN.
    const line = cumulativeSpending(october, ledger, "2025-10", 30)
    expect(line).toHaveLength(30)
    expect(line.every(Number.isFinite)).toBe(true)
    expect(line.at(-1)).toBe(1500)
  })
})

describe("balanceSeries", () => {
  it("takes the day's closing balance from the booking no other one continues from", () => {
    // Exported newest first and in no order within the day: 100 -> 70 -> 50.
    const series = balanceSeries([
      booking({ booking_date: "2025-03-02", amount_cents: -2000, balance_cents: 5000 }),
      booking({ booking_date: "2025-03-02", amount_cents: -3000, balance_cents: 7000 }),
      booking({ booking_date: "2025-03-01", amount_cents: 10000, balance_cents: 10000 }),
    ])
    expect(series).toEqual([["2025-03-01", 10000], ["2025-03-02", 5000]])
  })

  it("continues from the last known balance on a day without one", () => {
    const series = balanceSeries([
      booking({ booking_date: "2025-03-01", amount_cents: 10000, balance_cents: 110000 }),
      booking({ booking_date: "2025-03-02", amount_cents: -5000 }),
    ])
    expect(series).toEqual([["2025-03-01", 110000], ["2025-03-02", 105000]])
  })

  it("leaves bookings in another currency out of the balance", () => {
    const series = balanceSeries([
      booking({ booking_date: "2025-03-01", amount_cents: 10000, balance_cents: 10000 }),
      booking({ booking_date: "2025-03-01", amount_cents: 9900, balance_cents: 9900, currency: "USD", account_iban: "US1" }),
    ])
    expect(series).toEqual([["2025-03-01", 10000]])
  })
})

describe("bookings in another currency", () => {
  const mixed = [
    booking({ booking_date: "2025-03-01", amount_cents: 10000 }),
    booking({ booking_date: "2025-03-01", amount_cents: 10000, currency: "USD" }),
    booking({ booking_date: "2025-03-02", amount_cents: -2000, currency: "USD" }),
  ]

  it("are not added into totals", () => {
    expect(totals(mixed, ledger)).toMatchObject({ income: 10000, spending: 0, count: 1 })
  })

  it("are counted per currency for the notice", () => {
    expect(foreignCurrencies(mixed)).toEqual(new Map([["USD", 2]]))
    expect(currencyNotice(foreignCurrencies(mixed))).toBe("2 bookings in USD are not included in these totals.")
    expect(currencyNotice(new Map())).toBe("")
  })
})
