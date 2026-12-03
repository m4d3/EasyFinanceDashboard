import { afterEach, describe, expect, it } from "vitest"
import { setLanguageSetting } from "@/lib/language"
import { keptSplitText, reachedText } from "./editFeedback"

afterEach(() => setLanguageSetting("en"))

describe("reachedText in German", () => {
  it("counts with German plurals, the vanished bookings included", () => {
    setLanguageSetting("de")
    expect(reachedText([4, 4, 9], 1)).toBe("für 1 Buchung (1 ausgewählte Buchung gab es nicht mehr)")
    expect(reachedText([1, 2, 3], 3)).toBe("für 3 Buchungen")
  })

  it("names the split bookings a category change left alone", () => {
    setLanguageSetting("de")
    expect(reachedText([1, 2, 3], 3, 1)).toBe("für 2 Buchungen")
    expect(keptSplitText(1)).toBe("1 aufgeteilte Buchung behielt ihre Teile.")
  })
})
