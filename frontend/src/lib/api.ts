import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import * as sdk from "@/api/generated"
import { t } from "@/i18n"
import type { ApiError, Category, RecurringSeries, Rule, Transaction } from "@/api/generated"
import { messageText } from "./messages"

export type { Account, AppInfo, Category, ImportPreview, ImportRecord, RecurringSeries, Rule, RuleInput, TagSummary, Transaction } from "@/api/generated"

type Result<T> = { data?: T; error?: unknown; response?: Response }

/** Unwrap an SDK call into its data, turning the API's `{detail, code, params}` into a readable Error. */
export async function call<T>(request: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await request
  if (error !== undefined || (response && !response.ok)) throw new Error(describe(error, response))
  return data as T
}

/** The error in the current language by its code; the English `detail` for a code the catalog lacks. */
function describe(error: unknown, response?: Response): string {
  const body = error as Partial<ApiError> | undefined
  return messageText(body?.code, body?.params, english(body?.detail, response))
}

function english(detail: unknown, response?: Response): string {
  if (typeof detail === "string") return detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    return `${first.loc?.slice(1).join(" ") || t("lib.error.input")}: ${first.msg ?? t("lib.error.invalidValue")}`
  }
  if (!response) return t("lib.error.serverDown")
  return t("lib.error.requestFailed", { status: response.status })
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
/** The series detected among one account's bookings, or among all of them when `account` is "". Nothing
 * is asked while `account` is null (the account list is still unknown): the answer would be for the wrong scope. */
export const useRecurring = (account: string | null) => useQuery({ queryKey: [...keys.recurring, account ?? ""], ...forever,
  enabled: account !== null,
  queryFn: () => call<RecurringSeries[]>(sdk.listRecurring({ query: account ? { account } : undefined })) })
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
