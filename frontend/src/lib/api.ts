import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import * as sdk from "@/api/generated"
import type { Category, RecurringSeries, Rule, Transaction } from "@/api/generated"

export type { Account, AppInfo, Category, ImportPreview, ImportRecord, RecurringSeries, Rule, RuleInput, TagSummary, Transaction } from "@/api/generated"

type Result<T> = { data?: T; error?: unknown; response?: Response }

/** Unwrap an SDK call into its data, turning FastAPI's `{detail}` into a readable Error. */
export async function call<T>(request: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await request
  if (error !== undefined || (response && !response.ok)) throw new Error(describe(error, response))
  return data as T
}

function describe(error: unknown, response?: Response): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail
  if (typeof detail === "string") return detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    return `${first.loc?.slice(1).join(" ") || "Input"}: ${first.msg ?? "invalid value"}`
  }
  if (!response) return "The local app server is not answering. Restart Finance Dashboard."
  return `The request failed (${response.status}). Try again; restart the app if it keeps failing.`
}

// Every query key in one place. Mutations still refresh them all (useDataMutation): one rule pass on
// the server can change categories, tags, recurring series and counts at once.
export const keys = {
  transactions: ["transactions"], categories: ["categories"], rules: ["rules"], tags: ["tags"],
  recurring: ["recurring"], imports: ["imports"], info: ["info"], accounts: ["accounts"],
} as const

const forever = { staleTime: Infinity }

export const useTransactions = () => useQuery({ queryKey: keys.transactions, ...forever,
  queryFn: () => call<Transaction[]>(sdk.listTransactions()) })
export const useCategories = () => useQuery({ queryKey: keys.categories, ...forever,
  queryFn: () => call<Category[]>(sdk.listCategories()) })
export const useRules = () => useQuery({ queryKey: keys.rules, ...forever, queryFn: () => call<Rule[]>(sdk.listRules()) })
export const useTags = () => useQuery({ queryKey: keys.tags, ...forever, queryFn: () => call(sdk.listTags()) })
export const useRecurring = () => useQuery({ queryKey: keys.recurring, ...forever,
  queryFn: () => call<RecurringSeries[]>(sdk.listRecurring()) })
export const useImports = () => useQuery({ queryKey: keys.imports, ...forever, queryFn: () => call(sdk.listImports()) })
export const useInfo = () => useQuery({ queryKey: keys.info, queryFn: () => call(sdk.getInfo()) })
export const useAccounts = () => useQuery({ queryKey: keys.accounts, ...forever, queryFn: () => call(sdk.listAccounts()) })

/** A mutation that refreshes everything derived from bookings once it lands. */
export function useDataMutation<Input, Output>(run: (input: Input) => Promise<Output>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: run,
    onSettled: () => client.invalidateQueries(),
  })
}

export interface TransactionChange {
  ids: number[]
  set_category?: boolean
  category_id?: number | null
  add_tags?: string[]
  remove_tags?: string[]
  note?: string
}

export const updateTransactions = (body: TransactionChange) => call(sdk.updateTransactions({ body }))
export { sdk }
