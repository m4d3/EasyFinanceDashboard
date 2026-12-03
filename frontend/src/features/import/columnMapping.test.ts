import { describe, expect, it } from "vitest"
import type { ColumnMapping, ImportLayout, ImportPreview } from "@/api/generated"
import { asksForColumns, assign, currencyCode, isComplete, startingMapping } from "./columnMapping"
import { applyPreview, nextId, remap, type Pending } from "./pendingFiles"

const layout = (saved: ColumnMapping | null, suggested: Record<string, string> = {}): ImportLayout =>
  ({ columns: [{ name: "Posted", examples: ["03.01.2025"] }, { name: "Value", examples: ["-49,90"] }], saved, suggested })
const blank: ColumnMapping = { columns: {}, month_first: null, invert: false, currency: "EUR" }

describe("a column assignment", () => {
  it("asks for columns on an unrecognised layout or a stale assignment, not on other refusals", () => {
    expect(asksForColumns({ code: "header_missing" })).toBe(true)
    expect(asksForColumns({ code: "mapping_stale" })).toBe(true)
    expect(asksForColumns({ code: "file_empty" })).toBe(false)
    expect(asksForColumns(undefined)).toBe(false)
  })

  it("is complete with a booking date and an amount, or a booking date and both debit and credit", () => {
    const dated = assign(blank, "booking_date", "Posted")
    expect(isComplete(dated)).toBe(false)
    expect(isComplete(assign(dated, "amount", "Value"))).toBe(true)
    expect(isComplete(assign(dated, "debit", "Out"))).toBe(false)
    expect(isComplete(assign(assign(dated, "debit", "Out"), "credit", "In"))).toBe(true)
  })

  it("unassigns a field chosen as not in the file, and leaves the given assignment as it was", () => {
    const dated = assign(blank, "booking_date", "Posted")
    expect(assign(dated, "booking_date", "").columns).toEqual({})
    expect(dated.columns).toEqual({ booking_date: "Posted" })
  })

  it("starts from the assignment saved for the columns, else from what their names give away", () => {
    const saved = { ...blank, columns: { booking_date: "Posted", amount: "Value" } }
    expect(startingMapping(layout(saved, { purpose: "Value" }))).toBe(saved)
    expect(startingMapping(layout(null, { purpose: "Details" }))).toEqual({ ...blank, columns: { purpose: "Details" } })
  })

  it("sends a currency only once it is a three-letter code", () => {
    expect(currencyCode("u")).toBeUndefined()
    expect(currencyCode(" usd ")).toBe("USD")
    expect(currencyCode("US$")).toBeUndefined()
  })
})

describe("a new assignment while a preview is on its way", () => {
  const preview = (rows_new: number) => ({ rows_new }) as ImportPreview
  const file = (): Pending => ({ id: nextId(), request: 0, name: "x.csv", content: "", mapping: blank })
  const complete = { ...blank, columns: { booking_date: "Posted", amount: "Value" } }

  it("drops the answer to the earlier assignment, so the import never sends a preview it did not show", () => {
    let list = [file()]
    const id = list[0].id
    list = remap(list, id, complete, true)
    const first = list[0].request
    list = remap(list, id, { ...complete, invert: true }, true)
    list = applyPreview(list, id, first, { preview: preview(3) })
    expect(list[0].preview).toBeUndefined()
    expect(list[0].checking).toBe(true)
  })

  it("clears the shown preview when the assignment becomes incomplete", () => {
    let list: Pending[] = [{ ...file(), preview: preview(3) }]
    const id = list[0].id
    const pending = list[0].request
    list = remap(list, id, assign(complete, "amount", ""), false)
    expect(list[0]).toMatchObject({ preview: undefined, checking: false })
    list = applyPreview(list, id, pending, { preview: preview(3) })
    expect(list[0].preview).toBeUndefined()
  })
})
