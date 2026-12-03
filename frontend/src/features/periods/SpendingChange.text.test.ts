import { afterEach, describe, expect, it } from "vitest"
import { setLanguageSetting } from "@/lib/language"
import { netChangeText, periodLabel, scopeName, unavailableText } from "./SpendingChange"

afterEach(() => setLanguageSetting("en"))

describe("spending change text", () => {
  it("reads a change of +120 euros as a net increase of €120.00", () => {
    expect(netChangeText(12000)).toBe("Net increase of €120.00")
    expect(netChangeText(-4000)).toBe("Net decrease of €40.00")
    expect(netChangeText(0)).toBe("No net change")
  })

  it("says the comparison is unavailable when there is no previous data", () => {
    expect(unavailableText(null)).toBe("Comparison unavailable: no earlier month is imported.")
    expect(unavailableText("2026-04")).toBe("Comparison unavailable: no bookings in April 2026.")
  })

  it("labels a month the import covers only in part with its dates", () => {
    expect(periodLabel("2026-05", "2026-01-01", "2026-05-14")).toBe("May 2026 (partial: 1 May – 14 May)")
    expect(periodLabel("2026-04", "2026-01-01", "2026-05-14")).toBe("April 2026")
  })

  it("names the account scope of the bookings", () => {
    const accounts = [{ key: "DE1", name: "Giro" }] as Parameters<typeof scopeName>[0]["accounts"]
    expect(scopeName({ scope: "", accounts })).toBe("All accounts")
    expect(scopeName({ scope: "DE1", accounts })).toBe("Giro")
  })

  it("speaks German when German is chosen", () => {
    setLanguageSetting("de")
    // Intl puts a no-break space between the amount and the euro sign.
    expect(netChangeText(12000)).toBe("Insgesamt 120,00 € mehr")
  })
})
