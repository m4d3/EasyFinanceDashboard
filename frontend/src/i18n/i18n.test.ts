import { afterEach, describe, expect, it, vi } from "vitest"
import { setLanguageSetting } from "@/lib/language"
import { englishSections } from "./en"
import { formatMessage, t } from "."

afterEach(() => {
  setLanguageSetting("system")
  vi.unstubAllGlobals()
})

describe("formatMessage", () => {
  it("fills each {name} and formats numbers in the formatting locale", () => {
    expect(formatMessage("Moved to {folder}.", { folder: "D:\\Finance" }, "en", "en-GB")).toBe("Moved to D:\\Finance.")
    expect(formatMessage("{count} von {total}", { count: 3, total: 12500 }, "de", "de-DE")).toBe("3 von 12.500")
    expect(formatMessage("{count} of {total}", { count: 3, total: 12500 }, "en", "en-GB")).toBe("3 of 12,500")
  })

  it("leaves a {name} without a value visible", () => {
    expect(formatMessage("Moved to {folder}.", {}, "en", "en-GB")).toBe("Moved to {folder}.")
  })

  it("picks the plural form by the text language", () => {
    const message = { one: "{n} Buchung", other: "{n} Buchungen" }
    expect(formatMessage(message, { n: 1 }, "de", "de-DE")).toBe("1 Buchung")
    expect(formatMessage(message, { n: 0 }, "de", "de-DE")).toBe("0 Buchungen")
    expect(formatMessage(message, { n: 2 }, "de", "de-DE")).toBe("2 Buchungen")
  })
})

describe("t", () => {
  it("shows English plurals with English digit grouping", () => {
    setLanguageSetting("en")
    expect(t("nav.uncategorised", { n: 1 })).toBe("1 booking without a category")
    expect(t("nav.uncategorised", { n: 1234 })).toBe("1,234 bookings without a category")
    expect(t("nav.overview")).toBe("Overview")
  })

  it("shows German plurals with German digit grouping", () => {
    setLanguageSetting("de")
    expect(t("nav.uncategorised", { n: 1 })).toBe("1 Buchung ohne Kategorie")
    expect(t("nav.uncategorised", { n: 1234 })).toBe("1.234 Buchungen ohne Kategorie")
    expect(t("nav.overview")).toBe("Übersicht")
  })

  it("follows a switch at once, with no reload", () => {
    setLanguageSetting("en")
    expect(t("nav.settings")).toBe("Settings")
    setLanguageSetting("de")
    expect(t("nav.settings")).toBe("Einstellungen")
  })

  it("follows the system language on the system setting", () => {
    vi.stubGlobal("navigator", { language: "de-AT" })
    expect(t("nav.settings")).toBe("Einstellungen")
    vi.stubGlobal("navigator", { language: "fr-FR" })
    expect(t("nav.settings")).toBe("Settings")
  })
})

describe("catalog sections", () => {
  // Spreading the sections into one catalog would let a later section silently override a key.
  it("share no key, and each key outside common starts with its section name", () => {
    const seen = new Map<string, string>()
    for (const [section, messages] of Object.entries(englishSections)) {
      for (const key of Object.keys(messages)) {
        expect(seen.get(key), `${key} is in ${seen.get(key)} and ${section}`).toBeUndefined()
        seen.set(key, section)
        if (section !== "common") expect(key.startsWith(`${section}.`), `${key} in ${section}`).toBe(true)
      }
    }
  })
})
