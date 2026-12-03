import { afterEach, describe, expect, it } from "vitest"
import type { SkippedLine } from "@/api/generated"
import { setLanguageSetting } from "@/lib/language"
import { skippedSummary } from "./FilePreview"

afterEach(() => setLanguageSetting("en"))

// A preview as the API sends it: the English lines, and the same lines as code + params.
const preview = {
  skipped: ["Line 7: Cannot read the date '32.13.2025'. Expected a date such as 31.12.2025.", "Line 9: Something new."],
  skipped_details: [{ line: 7, code: "date_unreadable", params: { text: "32.13.2025" } },
    { line: 9, code: "added_by_a_newer_backend", params: {} }] as SkippedLine[],
  skipped_count: 2,
}

describe("a skipped import line", () => {
  it("reads in German from its code, and keeps the English line for an unknown code", () => {
    setLanguageSetting("de")
    expect(skippedSummary(preview)).toBe("2 Zeilen übersprungen: Zeile 7: Das Datum '32.13.2025' ist nicht lesbar. "
      + "Erwartet wird ein Datum wie 31.12.2025.; Line 9: Something new.")
  })

  it("reads as the API wrote it in English", () => {
    expect(skippedSummary(preview)).toBe(`2 lines skipped: ${preview.skipped.join("; ")}`)
  })
})
