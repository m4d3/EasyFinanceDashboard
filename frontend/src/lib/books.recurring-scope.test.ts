import { describe, expect, it } from "vitest"
import type { Account } from "@/api/generated"
import { accountScope } from "./books"

const account = (key: string) => ({ key }) as Account

describe("accountScope", () => {
  const known = [account("DE-A"), account("DE-B")]

  it("names the selected account, so each account asks for its own series", () => {
    expect(accountScope("DE-A", known)).toBe("DE-A")
    expect(accountScope("DE-B", known)).toBe("DE-B")
  })

  it("is every account for the all choice and for a selection that no longer exists", () => {
    expect(accountScope("all", known)).toBe("")
    expect(accountScope("DE-GONE", known)).toBe("")
  })

  it("is unknown until the accounts are loaded, so no series is asked for the wrong scope", () => {
    expect(accountScope("DE-A", undefined)).toBeNull()
  })
})
