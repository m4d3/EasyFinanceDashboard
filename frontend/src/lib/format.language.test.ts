import { afterEach, describe, expect, it, vi } from "vitest"
import { formatDate, money, percent } from "./format"
import { locale, setLanguageSetting } from "./language"

// Intl puts a no-break space before "€" in German; the comparison is about digits and order.
const plain = (text: string) => text.replace(/ | /g, " ")

afterEach(() => {
  setLanguageSetting("system")
  vi.unstubAllGlobals()
})

describe("number and date formats follow the language setting", () => {
  it("switches money between German and English without a reload", () => {
    setLanguageSetting("de")
    expect(plain(money(123456))).toBe("1.234,56 €")
    // The same formatter key under another language: a cache keyed without the locale would return German.
    setLanguageSetting("en")
    expect(plain(money(123456))).toBe("€1,234.56")
    setLanguageSetting("de")
    expect(plain(money(-123456, { sign: true }))).toBe("-1.234,56 €")
  })

  it("switches dates and percentages too", () => {
    setLanguageSetting("de")
    expect(formatDate("2026-12-03", "medium")).toContain("Dez")
    expect(plain(percent(0.25))).toBe("25 %")
    setLanguageSetting("en")
    expect(formatDate("2026-12-03", "medium")).toContain("Dec")
    expect(percent(0.25)).toBe("25%")
  })

  it("keeps the system's own region where it speaks the chosen language", () => {
    vi.stubGlobal("navigator", { language: "de-AT" })
    setLanguageSetting("de")
    expect(locale()).toBe("de-AT")
    setLanguageSetting("en")
    expect(locale()).toBe("en-GB")
    vi.stubGlobal("navigator", { language: "en-US" })
    expect(locale()).toBe("en-US")
  })

  it("keeps the system locale on the system setting, as before the setting existed", () => {
    vi.stubGlobal("navigator", { language: "fr-FR" })
    expect(locale()).toBe("fr-FR")
    vi.stubGlobal("navigator", { language: "" })
    expect(locale()).toBe("de-DE")
  })
})
