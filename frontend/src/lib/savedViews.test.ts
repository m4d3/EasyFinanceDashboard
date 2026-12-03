import { describe, expect, it } from "vitest"
import type { Account } from "@/api/generated"
import { applySearch, parseSearch, sortRows, type TxSearch } from "./filters"
import { adoptLegacyViews, captureView, nameProblem, parseViews, removeView, renameView, resolveView, viewsKey, type ViewContext } from "./savedViews"
import { UNCATEGORISED } from "./stats"
import { booking, category } from "./testing"

const GIRO = "DE02120300000000202051"
const SAVINGS = "DE89370400440532013000"
const account = (key: string, name: string) => ({ key, name } as Account)

// Database A: ids 3 and 4 are Groceries and Rent.
const groceries = category(3, "Groceries")
const rent = category(4, "Rent")
const accountsA = [account(GIRO, "Giro"), account(SAVINGS, "Savings")]
const febGiro = [
  booking({ booking_date: "2025-02-03", amount_cents: -900, account_iban: GIRO, category_id: 3, tags: ["job"] }),
  booking({ booking_date: "2025-02-20", amount_cents: -4500, account_iban: GIRO, category_id: 3, tags: ["job"] }),
  booking({ booking_date: "2025-02-11", amount_cents: -2500, account_iban: GIRO, category_id: 3, tags: ["job"] }),
]
const janGiro = [booking({ booking_date: "2025-01-15", amount_cents: -700, account_iban: GIRO, category_id: 3, tags: ["job"] })]
const noise = [
  booking({ booking_date: "2025-02-05", amount_cents: -100, account_iban: SAVINGS, category_id: 3, tags: ["job"] }),
  booking({ booking_date: "2025-02-06", amount_cents: -100, account_iban: GIRO, category_id: 4, tags: ["job"] }),
  booking({ booking_date: "2025-02-07", amount_cents: -100, account_iban: GIRO, category_id: 3 }),
]
const contextA = (txs = [...febGiro, ...janGiro, ...noise]): ViewContext => ({ accounts: accountsA, categories: [groceries, rent], tags: ["job"], txs })

/** What the Transactions page lists once the view is open: the sidebar account narrows first, then filter and sort. */
function listed(view: ReturnType<typeof captureView>, context: ViewContext) {
  const { search, account: scope } = resolveView(view, context)
  const scoped = scope === "all" ? context.txs : context.txs.filter(tx => tx.account_iban === scope)
  return sortRows(applySearch(scoped, search), search, () => "", () => "").map(tx => tx.id)
}

const search: TxSearch = { categories: [3], tags: ["job"], sort: "amount", order: "desc", from: "2025-02-01", to: "2025-02-28" }

describe("the filter a view stores", () => {
  it("survives the address round trip: several categories, tags, a non-default sort and an uncategorised choice", () => {
    const wide: TxSearch = { ...search, q: "rewe 12,99", categories: [3, 4, UNCATEGORISED], tags: ["job", "pay"], direction: "out", min: 1.5, recurring: "any", uncategorised: true }
    expect(parseSearch(JSON.parse(JSON.stringify(wide)))).toEqual({ ...wide, max: undefined })
  })

  it("keeps the currency through saving, a restart and opening, and lists only that currency", () => {
    const dollars = booking({ booking_date: "2025-02-08", amount_cents: -300, account_iban: GIRO, category_id: 3, tags: ["job"], currency: "USD" })
    const context = contextA([...febGiro, dollars])
    const saved = captureView("c", "Dollar groceries", { ...search, currency: "USD" }, GIRO, { kind: "fixed" }, context)
    const [back] = parseViews(JSON.parse(JSON.stringify([saved])))
    expect(resolveView(back, context).search.currency).toBe("USD")
    expect(listed(back, context)).toEqual([dollars.id])
  })
})

describe("fixed and rolling periods", () => {
  const fixed = captureView("a", "Feb groceries", search, GIRO, { kind: "fixed" }, contextA())
  const rolling = captureView("b", "Last two months", { ...search, from: undefined, to: undefined }, GIRO, { kind: "rolling", months: 2 }, contextA())
  // The views as they come back after the app restarts: through their stored text.
  const [fixedBack, rollingBack] = parseViews(JSON.parse(JSON.stringify([fixed, rolling])))

  it("return the saved bookings, in the saved order and account, after a restart", () => {
    expect(fixedBack).toEqual(fixed)
    expect(listed(fixedBack, contextA())).toEqual([febGiro[0].id, febGiro[2].id, febGiro[1].id])
    // Rolling: February and January, both in the Giro account only; amount descending (least negative first).
    expect(listed(rollingBack, contextA())).toEqual([febGiro[0].id, janGiro[0].id, febGiro[2].id, febGiro[1].id].sort((a, b) => {
      const all = [...febGiro, ...janGiro]
      return all.find(tx => tx.id === b)!.amount_cents - all.find(tx => tx.id === a)!.amount_cents
    }))
  })

  it("after a later month is imported the fixed view keeps its period and the rolling one advances", () => {
    const march = booking({ booking_date: "2025-03-09", amount_cents: -300, account_iban: GIRO, category_id: 3, tags: ["job"] })
    const later = contextA([...febGiro, ...janGiro, ...noise, march])
    expect(listed(fixedBack, later)).toEqual([febGiro[0].id, febGiro[2].id, febGiro[1].id])
    const rolled = listed(rollingBack, later)
    expect(rolled).toContain(march.id)
    expect(rolled).not.toContain(janGiro[0].id)
    expect(resolveView(rollingBack, later).search).toMatchObject({ from: "2025-02-01", to: "2025-03-09" })
  })

  it("anchors a rolling period at the newest booking of its own account, not of all accounts", () => {
    const late = booking({ booking_date: "2025-06-01", amount_cents: -1, account_iban: SAVINGS, category_id: 3, tags: ["job"] })
    expect(resolveView(rollingBack, contextA([...febGiro, ...janGiro, late])).search.to).toBe("2025-02-20")
  })
})

describe("a view belongs to its database", () => {
  // Database B reuses the numeric ids: its category 3 is Rent, and it has no Groceries at all.
  const rentB = category(3, "Rent")
  const contextB: ViewContext = {
    accounts: [account(GIRO, "Giro")], categories: [rentB], tags: [],
    txs: [booking({ booking_date: "2025-02-04", amount_cents: -80000, account_iban: GIRO, category_id: 3 })],
  }
  const view = captureView("a", "Feb groceries", search, GIRO, { kind: "fixed" }, contextA())

  it("is stored under a key of its own database, so the other one finds none", () => {
    const storage = new Map<string, string>()
    const keyA = viewsKey({ database_id: "a".repeat(32) })
    const keyB = viewsKey({ database_id: "b".repeat(32) })
    storage.set(keyA, JSON.stringify([view]))
    expect(keyA).not.toBe(keyB)
    expect(parseViews(JSON.parse(storage.get(keyA)!))).toHaveLength(1)
    expect(parseViews(JSON.parse(storage.get(keyB) ?? "[]"))).toEqual([])
  })

  it("keeps its key when the database file moves to another folder", () => {
    const id = "c".repeat(32)
    expect(viewsKey({ database_id: id, data_folder: "D:\\Old", database_file: "D:\\Old\\finance.db" } as never))
      .toBe(viewsKey({ database_id: id, data_folder: "E:\\New", database_file: "E:\\New\\finance.db" } as never))
  })

  it("never selects bookings by an id it saved: the category is found by name and reported when absent", () => {
    expect(JSON.stringify(view)).not.toMatch(/"categories":\[3\]/)
    const resolved = resolveView(view, contextB)
    expect(resolved.search.categories).toBeUndefined()
    expect(resolved.missing.categories).toEqual(["Groceries"])
  })
})

describe("what a view names but the database lost is reported", () => {
  it("lists the missing account, category and tag so a narrow view is not silently broadened", () => {
    const view = captureView("a", "Old", search, SAVINGS, { kind: "fixed" }, contextA())
    const resolved = resolveView(view, { accounts: [account(GIRO, "Giro")], categories: [rent], tags: [], txs: [] })
    expect(resolved.missing).toEqual({ account: "Savings", categories: ["Groceries"], tags: ["job"] })
    expect(resolved.account).toBe("all")
    expect(resolved.search.tags).toEqual(["job"])
  })

  it("follows its account when a reimport moved the bookings to the account of their CSV layout", () => {
    const view = captureView("a", "Shared", search, "account:generic", { kind: "fixed" }, contextA())
    const moved = { ...account("csv-d1d02da4", "My bank"), moved_from: ["account:generic"] }
    const resolved = resolveView(view, { ...contextA(), accounts: [account(GIRO, "Giro"), moved] })
    expect(resolved.account).toBe("csv-d1d02da4")
    expect(resolved.missing.account).toBeUndefined()
  })

  it("reports the account when its bookings went to several accounts, rather than pick one", () => {
    const view = captureView("a", "Joint card", search, "card:barclaycard", { kind: "fixed" }, contextA())
    const cards = ["1234", "9876"].map(last4 => ({ ...account(`card:barclaycard:${last4}`, last4), moved_from: ["card:barclaycard"] }))
    const resolved = resolveView(view, { ...contextA(), accounts: cards })
    expect(resolved.account).toBe("all")
    expect(resolved.missing.account).toBe("card:barclaycard")
  })

  it("reports nothing when everything still exists", () => {
    const view = captureView("a", "Ok", search, GIRO, { kind: "fixed" }, contextA())
    expect(resolveView(view, contextA()).missing).toEqual({ categories: [], tags: [] })
  })
})

describe("views saved before databases had an id", () => {
  const memory = () => {
    const items = new Map<string, string>()
    return { items, getItem: (key: string) => items.get(key) ?? null, setItem: (key: string, value: string) => void items.set(key, value),
      removeItem: (key: string) => void items.delete(key) }
  }
  const before = { database_id: "d".repeat(32), data_folder: "D:\\Finance", database_file: "D:\\Finance\\finance.db" }
  const moved = { ...before, data_folder: "E:\\Elsewhere", database_file: "E:\\Elsewhere\\finance.db" }
  const stored = JSON.stringify([captureView("a", "Old view", {}, "all", { kind: "fixed" }, contextA())])
  const readViews = (storage: ReturnType<typeof memory>, info: typeof before) => parseViews(JSON.parse(storage.getItem(prefix(viewsKey(info))) ?? "[]"))
  const prefix = (key: string) => `app.${key}`

  it("move to the id key the first time they are seen, and the old entry goes", () => {
    const storage = memory()
    storage.setItem(prefix(`views.${before.data_folder}|${before.database_file}`), stored)
    adoptLegacyViews(storage, prefix, before)
    expect(readViews(storage, before).map(view => view.name)).toEqual(["Old view"])
    expect([...storage.items.keys()]).toEqual([prefix(viewsKey(before))])
  })

  it("then survive a move of the database file, which changes the old key but not the id", () => {
    const storage = memory()
    storage.setItem(prefix(`views.${before.data_folder}|${before.database_file}`), stored)
    adoptLegacyViews(storage, prefix, before)
    adoptLegacyViews(storage, prefix, moved) // the app reopens on the moved file: nothing under its old-style key
    expect(readViews(storage, moved).map(view => view.name)).toEqual(["Old view"])
  })

  it("never overwrite views already saved under the id, and leave a path with no views alone", () => {
    const storage = memory()
    const legacy = prefix(`views.${before.data_folder}|${before.database_file}`)
    storage.setItem(legacy, stored)
    storage.setItem(prefix(viewsKey(before)), "[]")
    adoptLegacyViews(storage, prefix, before)
    expect(readViews(storage, before)).toEqual([])
    expect(storage.getItem(legacy)).toBe(stored)
    const empty = memory()
    adoptLegacyViews(empty, prefix, before)
    expect(empty.items.size).toBe(0)
  })
})

describe("naming, renaming and deleting", () => {
  const one = captureView("a", " First ", {}, "all", { kind: "fixed" }, contextA())
  const two = captureView("b", "Second", {}, "all", { kind: "fixed" }, contextA())

  it("trims names and refuses an empty, overlong or taken one, but lets a view keep its own name", () => {
    expect(one.name).toBe("First")
    expect(nameProblem([one, two], "  ")).toBe("empty")
    expect(nameProblem([one, two], "x".repeat(61))).toBe("tooLong")
    expect(nameProblem([one, two], "second")).toBe("taken")
    expect(nameProblem([one, two], "SECOND", "b")).toBeNull()
  })

  it("renames and deletes one view without touching the other", () => {
    expect(renameView([one, two], "a", " Renamed ").map(view => view.name)).toEqual(["Renamed", "Second"])
    expect(removeView([one, two], "a")).toEqual([two])
  })

  it("drops a damaged stored entry instead of failing", () => {
    expect(parseViews([one, { id: 1 }, null, { ...two, period: { kind: "rolling", months: 0 } }, "x"])).toEqual([one])
    expect(parseViews("broken")).toEqual([])
  })
})
