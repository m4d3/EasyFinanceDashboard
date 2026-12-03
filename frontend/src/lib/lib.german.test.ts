import { afterAll, beforeAll, describe, expect, it } from "vitest"
import { KIND_NAMES, currencyNotice } from "./format"
import { buildInsights } from "./insights"
import { setLanguageSetting } from "./language"
import { presets } from "./period"
import { makeLedger } from "./stats"
import { booking } from "./testing"

describe("text built in lib/ follows the language setting", () => {
  beforeAll(() => setLanguageSetting("de"))
  afterAll(() => setLanguageSetting("system"))

  it("writes the foreign-currency notice in German with the right plural", () => {
    expect(currencyNotice(new Map([["USD", 1]]))).toBe("1 Buchung in USD ist in diesen Summen nicht enthalten.")
    expect(currencyNotice(new Map([["USD", 2], ["GBP", 1]]))).toBe("3 Buchungen in GBP, USD sind in diesen Summen nicht enthalten.")
  })

  it("names account kinds and period presets in German, read at use time", () => {
    expect(KIND_NAMES.checking).toBe("Girokonto")
    expect(presets.find(([key]) => key === "last-month")?.[1]).toBe("Letzter Monat")
    setLanguageSetting("en")
    expect(KIND_NAMES.checking).toBe("Checking")
    expect(presets.find(([key]) => key === "last-month")?.[1]).toBe("Last month")
    setLanguageSetting("de")
  })

  it("writes an insight title and detail in German", () => {
    const rows = [booking({ booking_date: "2025-03-02", amount_cents: -2000 }), booking({ booking_date: "2025-03-03", amount_cents: 1000 })]
    const [first, second] = buildInsights(rows, { from: "2025-03-01", to: "2025-03-31" }, makeLedger([]), [])
    expect(first.title).toContain("mehr ausgegeben als eingenommen")
    expect(first.detail).toBe("Die größten Kategorien unten zeigen, woher die Differenz kommt.")
    expect(second.title).toMatch(/^Größte Zahlung: .* an /)
  })
})
