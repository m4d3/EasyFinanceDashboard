import { describe, expect, it } from "vitest"
import { keptSplitText, reachedText } from "./editFeedback"

describe("reachedText", () => {
  it("counts the bookings the server edited, not the ids that were sent", () => {
    expect(reachedText([4, 4, 9], 1)).toBe("for 1 booking (1 selected booking no longer existed)")
    expect(reachedText([1, 2, 3], 3)).toBe("for 3 bookings")
  })

  it("counts a repeated id once", () => {
    expect(reachedText([5, 5], 1)).toBe("for 1 booking")
  })

  it("leaves the split bookings a category change skipped out of the count and names them apart", () => {
    expect(reachedText([1, 2, 3], 3, 1)).toBe("for 2 bookings")
    expect(reachedText([1, 2, 3, 4], 3, 2)).toBe("for 1 booking (1 selected booking no longer existed)")
    expect(keptSplitText(1)).toBe("1 split booking kept its parts.")
    expect(keptSplitText(2)).toBe("2 split bookings kept their parts.")
    expect(keptSplitText(0)).toBe("")
  })
})
