import { describe, expect, it } from "vitest"
import { money } from "./format"

describe("money with a stored currency that is not an ISO code", () => {
  it("does not throw and keeps the original amount", () => {
    expect(() => money(1234, { currency: "€" })).not.toThrow()
    const text = money(-1234, { currency: "€", sign: true })
    expect(text).toMatch(/12[.,]34/)
    expect(text).toContain("€")
  })

  it("shows the raw text, not a guessed denomination", () => {
    expect(money(500, { currency: "??" })).not.toMatch(/€/)
    expect(money(500, { currency: "" })).not.toMatch(/€/)
  })

  it("still formats a valid code as that currency", () => {
    expect(money(500, { currency: "USD" })).toMatch(/\$|USD/)
  })
})
