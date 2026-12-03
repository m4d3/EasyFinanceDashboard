import { useCallback, useMemo, useSyncExternalStore } from "react"
import type { Account, Category, RecurringSeries, Transaction } from "@/api/generated"
import { useAccounts, useCategories, useRecurring, useTransactions } from "./api"
import { type Ledger, makeLedger } from "./stats"
import { storageKey } from "./storage"

const listeners = new Set<() => void>()
const subscribe = (listener: () => void) => { listeners.add(listener); return () => listeners.delete(listener) }

/** A value remembered in this computer's browser storage (WebView2 profile), shared by every component using the key. */
export function usePersisted<T>(key: string, fallback: T): [T, (value: T) => void] {
  const raw = useSyncExternalStore(subscribe, () => localStorage.getItem(storageKey(key)))
  const value = useMemo(() => {
    if (raw === null) return fallback
    try { return JSON.parse(raw) as T } catch { return fallback }
    // The fallback is a literal at every call site, so only the stored text can change the value.
  }, [raw])
  const set = useCallback((next: T) => {
    localStorage.setItem(storageKey(key), JSON.stringify(next))
    listeners.forEach(listener => listener())
  }, [key])
  return [value, set]
}

/** The month the Monthly page shows; the Overview and Yearly charts open it at a clicked month. */
export const useShownMonth = () => usePersisted<string>("monthly.month", "")

/** The account the sidebar selection narrows to: its key, "" for all accounts (also for a selection that no
 * longer exists), null while the account list is not known yet. */
export function accountScope(selected: string, accounts: Account[] | undefined) {
  if (!accounts) return null
  return accounts.some(item => item.key === selected) ? selected : ""
}

export interface Books {
  /** The account key `txs` and `recurring` are narrowed to; "" for all accounts. */
  scope: string
  /** Bookings of the accounts chosen in the sidebar, newest first. */
  txs: Transaction[]
  accounts: Account[]
  /** Accounts whose export carries a running balance; only these feed the balance chart. */
  balanceAccounts: Set<string>
  categories: Category[]
  ledger: Ledger
  /** Empty until `recurringReady`: an empty list then means "not loaded", not "no recurring payments". */
  recurring: RecurringSeries[]
  /** False while the series load or after their request failed; figures built from them must say so. */
  recurringReady: boolean
  /** Why the series are unavailable; null while they load. */
  recurringError: unknown
  retryRecurring: () => void
  earliest: string
  latest: string
}

/** Everything the analysis pages read, loaded once and cached until a change invalidates it. */
export function useBooks() {
  const transactions = useTransactions()
  const categories = useCategories()
  const accountList = useAccounts()
  const [account] = usePersisted<string>("account", "all")
  // Series are detected per account on the server: filtering whole series by one member booking kept
  // payments of the other accounts in their count, typical amount and cadence.
  const scope = accountScope(account, accountList.data)
  const recurring = useRecurring(scope)
  const { loading, error, recurringReady, recurringError } = booksAvailability({ transactions, categories, accounts: accountList, recurring })
  const { refetch: retryRecurring } = recurring

  const books = useMemo((): Books | null => {
    if (!transactions.data || !categories.data) return null
    const all = transactions.data
    const accounts = accountList.data ?? []
    const txs = scope ? all.filter(tx => tx.account_iban === scope) : all
    const balanceAccounts = new Set(accounts.length
      ? accounts.filter(item => item.has_balance).map(item => item.key)
      : all.filter(tx => tx.balance_cents != null).map(tx => tx.account_iban))
    return {
      scope: scope ?? "", txs, accounts, balanceAccounts, categories: categories.data, ledger: makeLedger(categories.data),
      recurring: recurringReady ? recurring.data ?? [] : [], recurringReady, recurringError, retryRecurring: () => void retryRecurring(),
      earliest: txs.at(-1)?.booking_date ?? "", latest: txs[0]?.booking_date ?? "",
    }
  }, [transactions.data, categories.data, recurring.data, recurringReady, recurringError, retryRecurring, accountList.data, scope])

  return {
    books, error, loading,
    // Only what failed is asked again; an answered query keeps its cache.
    retry: () => { for (const query of [transactions, categories, accountList]) if (query.isError) void query.refetch() },
  }
}

interface QueryState { data: unknown; error: unknown; isPending: boolean; isError: boolean }

/** What the analysis pages may show. Transactions, categories and accounts are needed for every figure: while
 * one is missing or failed the page shows loading or the error, never the combined books under one account.
 * Recurring series only feed some figures, so their failure keeps the page up and marks just those figures
 * unavailable: an empty fallback would read as a measured zero. */
export function booksAvailability(queries: Record<"transactions" | "categories" | "accounts" | "recurring", QueryState>) {
  const { transactions, categories, accounts, recurring } = queries
  return {
    loading: transactions.isPending || categories.isPending || accounts.isPending,
    error: transactions.error ?? categories.error ?? accounts.error ?? null,
    recurringReady: recurring.data !== undefined && !recurring.isError,
    recurringError: recurring.error ?? null,
  }
}
