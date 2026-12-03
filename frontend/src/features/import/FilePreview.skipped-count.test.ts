import { describe, expect, it } from "vitest"
import { skippedSummary } from "./FilePreview"

const examples = (count: number) => Array.from({ length: count }, (_, index) => `Line ${index + 2}: Cannot read the date`)

describe("skippedSummary", () => {
  it("reports every rejected line, not the number of examples", () => {
    const summary = skippedSummary({ skipped: examples(20), skipped_count: 100 })
    expect(summary).toMatch(/^100 lines skipped: Line 2: .*; Line 3: .*; Line 4: [^;]*$/)
  })

  it("reports fewer than the example limit as they are", () => {
    expect(skippedSummary({ skipped: examples(5), skipped_count: 5 })).toMatch(/^5 lines skipped: /)
    expect(skippedSummary({ skipped: examples(1), skipped_count: 1 })).toMatch(/^1 line skipped: Line 2/)
  })

  it("says nothing when no line was rejected", () => {
    expect(skippedSummary({ skipped: [], skipped_count: 0 })).toBe("")
  })
})
