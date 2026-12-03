import { describe, expect, it } from "vitest"
import { recurringAmount } from "./recurringAmount"

describe("recurringAmount", () => {
  it("formats a series in its own currency, not in euros", () => {
    const usd = recurringAmount({ typical_amount_cents: -999, currency: "USD" })
    expect(usd).toContain("$")
    expect(usd).not.toContain("€")
  })

  it("still shows a euro series in euros", () => {
    expect(recurringAmount({ typical_amount_cents: -999, currency: "EUR" })).toContain("€")
  })
})
