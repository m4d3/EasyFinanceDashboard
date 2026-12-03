import { afterEach, describe, expect, it } from "vitest"
import { setLanguageSetting } from "./language"
import { checkDraft, partCents, partText, startDraft } from "./splitDraft"
import { booking } from "./testing"

afterEach(() => setLanguageSetting("en"))

const debit = booking({ booking_date: "2026-11-03", amount_cents: -9000, category_id: 1 })

describe("the split editor's arithmetic", () => {
  it("reads amounts in the booking's direction; a minus sign is money the other way", () => {
    expect(partCents("65", -9000)).toBe(-6500)
    expect(partCents("65,00", -9000)).toBe(-6500)
    expect(partCents("-10", -9000)).toBe(1000)
    expect(partCents("12.5", 4000)).toBe(1250)
    expect([partCents("", -9000), partCents("0", -9000), partCents("abc", -9000)]).toEqual([null, null, null])
  })

  it("saves 65 + 25 of a 90.00 debit as signed parts", () => {
    expect(checkDraft([{ category_id: 1, text: "65" }, { category_id: 2, text: "25" }], -9000)).toEqual({
      left: 0, problem: null, parts: [{ category_id: 1, amount_cents: -6500 }, { category_id: 2, amount_cents: -2500 }],
    })
  })

  it("refuses 89.99, naming the cent still to allocate, and too much as negative", () => {
    expect(checkDraft([{ category_id: 1, text: "64,99" }, { category_id: 2, text: "25" }], -9000))
      .toEqual({ left: 1, problem: "unbalanced", parts: null })
    expect(checkDraft([{ category_id: 1, text: "70" }, { category_id: 2, text: "25" }], -9000).left).toBe(-500)
  })

  it("names what blocks a save: one part, an unreadable amount, a missing category", () => {
    expect(checkDraft([{ category_id: 1, text: "90" }], -9000).problem).toBe("few")
    expect(checkDraft([{ category_id: 1, text: "65" }, { category_id: 2, text: "" }], -9000)).toEqual({ left: 2500, problem: "unreadable", parts: null })
    expect(checkDraft([{ category_id: 1, text: "65" }, { category_id: null, text: "25" }], -9000).problem).toBe("category")
  })

  it("opens an unsplit booking as its whole amount plus an empty row, a split one as its parts", () => {
    expect(startDraft(debit)).toEqual([{ category_id: 1, text: "90.00" }, { category_id: null, text: "" }])
    setLanguageSetting("de")
    const split = { ...debit, splits: [{ category_id: 1, amount_cents: -6500 }, { category_id: 2, amount_cents: -2500 }] }
    expect(startDraft(split)).toEqual([{ category_id: 1, text: "65,00" }, { category_id: 2, text: "25,00" }])
    expect(partCents(partText(-123456, -9000), -9000)).toBe(-123456)
  })
})
