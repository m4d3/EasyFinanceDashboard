import { afterEach, describe, expect, it } from "vitest"
import { cadenceLabel } from "./format"
import { setLanguageSetting } from "./language"

afterEach(() => setLanguageSetting("en"))

// Every cadence backend/app/recurring.py reports (CADENCES there).
const cadences = ["weekly", "biweekly", "monthly", "bimonthly", "quarterly", "half-yearly", "yearly"]

describe("cadenceLabel", () => {
  it("names every cadence the detection reports, in English and in German", () => {
    expect(cadences.map(cadenceLabel)).toEqual(["weekly", "every two weeks", "monthly", "every two months", "quarterly", "half-yearly", "yearly"])
    setLanguageSetting("de")
    expect(cadences.map(cadenceLabel)).toEqual(["wöchentlich", "alle zwei Wochen", "monatlich", "alle zwei Monate", "vierteljährlich", "halbjährlich", "jährlich"])
  })

  it("shows a cadence this UI does not know as the API sent it", () => {
    setLanguageSetting("de")
    expect(cadenceLabel("fortnightly")).toBe("fortnightly")
    expect(cadenceLabel("constructor")).toBe("constructor")
  })
})
