import { describe, expect, it } from "vitest"
import { bookingMoney } from "./format"
import { dailySpending, makeLedger } from "./stats"
import { booking } from "./testing"

const eur = booking({ booking_date: "2025-03-10", amount_cents: -700, currency: "EUR" })
const usd = booking({ booking_date: "2025-03-10", amount_cents: -1200, currency: "USD" })

describe("bookingMoney", () => {
  it("shows each booking in its own currency", () => {
    expect(bookingMoney(eur)).toContain("€")
    expect(bookingMoney(eur)).not.toContain("$")
    expect(bookingMoney(usd)).toContain("$")
    expect(bookingMoney(usd)).not.toContain("€")
  })

  it("keeps the amount and its sign locale-formatted", () => {
    expect(bookingMoney(usd)).toMatch(/12[.,]00/)
    expect(bookingMoney(usd)).toMatch(/^[-−–]/)
  })
})

describe("calendar heat value", () => {
  it("counts only the euro booking of a day that also holds a USD booking", () => {
    expect(dailySpending([eur, usd], makeLedger([])).get("2025-03-10")).toBe(700)
  })
})
