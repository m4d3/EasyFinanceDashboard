import { describe, expect, it } from "vitest"
import { booksAvailability } from "./books"

/** What react-query reports for one query: waiting, failed, or answered (an empty answer included). */
const waiting = { data: undefined, error: null, isPending: true, isError: false }
const failed = (message: string) => ({ data: undefined, error: new Error(message), isPending: false, isError: true })
const answered = <T,>(data: T) => ({ data, error: null, isPending: false, isError: false })

const healthy = { transactions: answered([]), categories: answered([]), accounts: answered([]), recurring: answered([]) }

describe("booksAvailability", () => {
  it("is ready when every query answered, an empty list included", () => {
    expect(booksAvailability(healthy)).toEqual({ loading: false, error: null, recurringReady: true, recurringError: null })
  })

  it("fails the whole page when the account list fails: one account must not show the combined figures", () => {
    const state = booksAvailability({ ...healthy, accounts: failed("accounts down") })
    expect(state.error).toEqual(new Error("accounts down"))
  })

  it("keeps waiting while the account list is pending", () => {
    expect(booksAvailability({ ...healthy, accounts: waiting }).loading).toBe(true)
  })

  it("leaves the page usable but the recurring figures unavailable when only recurring fails", () => {
    const state = booksAvailability({ ...healthy, recurring: failed("recurring down") })
    expect(state).toEqual({ loading: false, error: null, recurringReady: false, recurringError: new Error("recurring down") })
  })

  it("holds the recurring figures back while they load instead of showing zero", () => {
    expect(booksAvailability({ ...healthy, recurring: waiting }).recurringReady).toBe(false)
  })

  it("does not trust recurring data from a refetch that failed", () => {
    const stale = { ...answered([]), error: new Error("again"), isError: true }
    expect(booksAvailability({ ...healthy, recurring: stale }).recurringReady).toBe(false)
  })

  it("recovers once the failed query answers", () => {
    expect(booksAvailability({ ...healthy, recurring: answered([]) }).recurringReady).toBe(true)
  })
})
