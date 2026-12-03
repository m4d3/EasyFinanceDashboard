import { describe, expect, it } from "vitest"
import { parseEuroInput, statementCheck } from "./statementCheck"
import { booking } from "./testing"

const march = { from: "2025-03-01", to: "2025-03-31" }
// Opening EUR 1,000 on 28 Feb, then salary +500, a settlement -100 and spending -40.
const opening = booking({ booking_date: "2025-02-28", amount_cents: 100000, balance_cents: 100000 })
const salary = booking({ booking_date: "2025-03-01", amount_cents: 50000, balance_cents: 150000 })
const settlement = booking({ booking_date: "2025-03-05", amount_cents: -10000, balance_cents: 140000, booking_text: "Settlement" })
const spending = booking({ booking_date: "2025-03-10", amount_cents: -4000, balance_cents: 136000 })

describe("statementCheck", () => {
  it("shows a zero difference when a typed closing of EUR 1,360 meets opening, salary, settlement and spending", () => {
    const check = statementCheck([opening, salary, settlement, spending], march, { closing: 136000 })
    expect(check.opening).toEqual({ cents: 100000, source: "bank", date: "2025-02-28" })
    expect(check.closing).toEqual({ cents: 136000, source: "statement", date: null })
    expect([check.movements, check.count, check.computed, check.difference]).toEqual([36000, 3, 136000, 0])
  })

  it("puts the computed balance EUR 40 above the statement when the EUR 40 debit is missing", () => {
    const check = statementCheck([opening, salary, settlement], march, { closing: 136000 })
    expect([check.computed, check.difference]).toEqual([140000, 4000])
  })

  it("lets the bank-reported balance of the last booking close the period, naming its day", () => {
    const check = statementCheck([opening, salary, settlement, spending], march)
    expect(check.closing).toEqual({ cents: 136000, source: "bank", date: "2025-03-10" })
    expect(check.window).toEqual({ from: "2025-03-01", to: "2025-03-10" })
    expect(check.difference).toBe(0)
  })

  it("lets a typed opening speak for the period start when no earlier booking carries a balance", () => {
    const check = statementCheck([salary, settlement, spending], march, { opening: 100000, closing: 136000 })
    expect([check.opening, check.window.from, check.difference]).toEqual([{ cents: 100000, source: "statement", date: null }, "2025-03-01", 0])
  })

  it("asks for an input when no booking before the period carries a balance", () => {
    const check = statementCheck([salary, settlement, spending], march, { closing: 136000 })
    expect([check.opening, check.computed, check.difference]).toEqual(["none", null, null])
  })

  it("asks for an input when same-day bookings do not settle the closing balance", () => {
    const sameDay = [
      booking({ booking_date: "2025-03-02", amount_cents: 1000, balance_cents: 11000 }),
      booking({ booking_date: "2025-03-02", amount_cents: -1000, balance_cents: 10000 }),
    ]
    const unsettled = statementCheck(sameDay, march, { opening: 10000 })
    expect([unsettled.closing, unsettled.computed, unsettled.difference]).toEqual(["ambiguous", null, null])
    // Typing the statement's closing resolves it.
    expect(statementCheck(sameDay, march, { opening: 10000, closing: 10000 }).difference).toBe(0)
  })

  it("refuses a bank closing dated before the period, so the 31 March balance cannot 'match' April", () => {
    const aprilRange = { from: "2025-04-01", to: "2025-04-30" }
    const bookings = [
      booking({ booking_date: "2025-03-31", amount_cents: -1000, balance_cents: 50000 }),
      booking({ booking_date: "2025-04-05", amount_cents: -12345 }),
      booking({ booking_date: "2025-04-20", amount_cents: -5000 }),
    ]
    const check = statementCheck(bookings, aprilRange)
    expect([check.closing, check.computed, check.difference]).toEqual(["none", null, null])
    // Typing the statement's closing still works against the 31 March opening.
    expect(statementCheck(bookings, aprilRange, { closing: 32655 }).difference).toBe(0)
  })

  it("never lets a day without a reported balance stand in for the statement", () => {
    const quiet = [opening, salary, booking({ booking_date: "2025-03-20", amount_cents: -500 })]
    const check = statementCheck(quiet, march)
    expect(check.closing).toEqual({ cents: 150000, source: "bank", date: "2025-03-01" })
  })

  it("keeps a missing balance unknown: no bookings means nothing to compare", () => {
    const check = statementCheck([], march)
    expect([check.opening, check.closing, check.computed, check.difference]).toEqual(["none", "none", null, null])
  })

  it("adds transfers in and out of the account and leaves other currencies out, counting them", () => {
    const rows = [opening, salary,
      booking({ booking_date: "2025-03-03", amount_cents: -20000, category_id: 7 }),
      booking({ booking_date: "2025-03-04", amount_cents: -999, currency: "USD" })]
    const check = statementCheck(rows, march, { closing: 130000 })
    expect([check.movements, check.count, check.foreign, check.difference]).toEqual([30000, 2, 1, 0])
  })
})

describe("parseEuroInput", () => {
  it.each([
    ["1.360,00", 136000], ["1,360.00", 136000], ["1360", 136000], ["1.360", 136000], ["-40,5", -4050],
    ["€ 12,34", 1234], ["+0,05", 5], ["12.34", 1234],
  ])("reads %s as %d cents", (text, cents) => expect(parseEuroInput(text)).toBe(cents))

  it.each(["", "abc", "1,2,3", "12.345,6.7", "--5"])("refuses %j", text => expect(parseEuroInput(text)).toBeNull())
})
