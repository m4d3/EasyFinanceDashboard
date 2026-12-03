import { describe, expect, it } from "vitest"
import type { ImportPreview } from "@/api/generated"
import type { PendingFile } from "./FilePreview"
import { batchNewCount } from "./ImportPage"

/** A previewed file whose new bookings have these identities; the other fields do not count here. */
const file = (name: string, fresh: string[]): PendingFile => ({
  name, content: "",
  preview: { rows_new: fresh.length, new_fingerprints: fresh } as ImportPreview,
})

describe("batchNewCount", () => {
  it("counts a new booking two files hold once", () => {
    expect(batchNewCount([file("ab.csv", ["a", "b"]), file("bc.csv", ["b", "c"])])).toBe(3)
    expect(batchNewCount([file("bc.csv", ["b", "c"]), file("ab.csv", ["a", "b"])])).toBe(3)
  })

  it("keeps two genuine occurrences of one booking", () => {
    expect(batchNewCount([file("twice.csv", ["a#0", "a#1"]), file("once.csv", ["a#0"])])).toBe(2)
  })

  it("adds nothing for a file whose preview failed", () => {
    const failed: PendingFile = { name: "broken.csv", content: "", error: "No transaction header found." }
    expect(batchNewCount([file("ab.csv", ["a", "b"]), failed])).toBe(2)
    expect(batchNewCount([failed])).toBe(0)
  })
})
