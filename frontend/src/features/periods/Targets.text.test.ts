import { afterEach, describe, expect, it } from "vitest"
import { setLanguageSetting } from "@/lib/language"
import { targetStatusText } from "./Targets"

afterEach(() => setLanguageSetting("en"))

describe("target status text", () => {
  it("reads 50 euros over and 70 euros left", () => {
    expect(targetStatusText(-5000)).toBe("€50.00 over")
    expect(targetStatusText(7000)).toBe("€70.00 left")
  })

  it("speaks German when German is chosen", () => {
    setLanguageSetting("de")
    // Intl puts a no-break space between the amount and the euro sign.
    expect(targetStatusText(-5000)).toBe("50,00 € darüber")
  })
})
