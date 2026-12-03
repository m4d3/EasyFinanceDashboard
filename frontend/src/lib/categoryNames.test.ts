import { afterEach, describe, expect, it } from "vitest"
import { categoryLabel, groupLabels } from "./categoryNames"
import { setLanguageSetting } from "./language"
import { categoryOf, makeLedger, spendingByCategory } from "./stats"
import { booking, category } from "./testing"

afterEach(() => setLanguageSetting("en"))

// As the API sends them: a starter category still named as seeded, one the owner renamed (the
// backend cleared its seed_key), and one the owner created (an older backend sends no key at all).
const groceries = category(1, "Groceries", { group: "Daily life", seed_key: "groceries", group_key: "daily_life" })
const renamed = category(2, "Food shop", { group: "Daily life", seed_key: null, group_key: "daily_life" })
const own = category(3, "Climbing", { group: "Hobbies" })
const joined = category(4, "Snacks", { group: "Daily life", seed_key: null, group_key: null })

describe("categoryLabel", () => {
  it("names a starter category in the current language while it keeps its seed key", () => {
    expect(categoryLabel(groceries)).toBe("Groceries")
    setLanguageSetting("de")
    expect(categoryLabel(groceries)).toBe("Lebensmittel")
  })

  it("keeps the owner's own name for a renamed or a created category", () => {
    setLanguageSetting("de")
    expect(categoryLabel(renamed)).toBe("Food shop")
    expect(categoryLabel(own)).toBe("Climbing")
    expect(categoryLabel({ name: "Unknown key", seed_key: "added_by_a_newer_backend" })).toBe("Unknown key")
  })

  it("is the name every page reads through categoryOf and the category sums", () => {
    setLanguageSetting("de")
    const ledger = makeLedger([groceries, own])
    expect(categoryOf(1, ledger).name).toBe("Lebensmittel")
    const spending = spendingByCategory([booking({ booking_date: "2025-03-01", amount_cents: -500, category_id: 1 })], ledger)
    expect(spending.map(item => [item.name, item.group])).toEqual([["Lebensmittel", "Alltag"]])
  })
})

describe("groupLabels", () => {
  it("names a starter group in the current language, for every category filed under it", () => {
    const label = groupLabels([groceries, renamed, own, joined])
    expect(label("Daily life")).toBe("Daily life")
    setLanguageSetting("de")
    expect(label("Daily life")).toBe("Alltag")
    expect(label("Hobbies")).toBe("Hobbies")
  })

  it("keeps a group the owner renamed", () => {
    setLanguageSetting("de")
    expect(groupLabels([{ group: "Everyday", group_key: null }])("Everyday")).toBe("Everyday")
  })
})
