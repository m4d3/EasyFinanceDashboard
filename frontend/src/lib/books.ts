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

export interface Books {
  /** Bookings of the accounts chosen in the sidebar, newest first. */
  txs: Transaction[]
  accounts: Account[]
  /** Accounts whose export carries a running balance; only these feed the balance chart. */
  balanceAccounts: Set<string>
  categories: Category[]
  ledger: Ledger
  recurring: RecurringSeries[]
  earliest: string
  latest: string
}

/** Everything the analysis pages read, loaded once and cached until a change invalidates it. */
export function useBooks() {
  const transactions = useTransactions()
  const categories = useCategories()
  const recurring = useRecurring()
  const accountList = useAccounts()
  const [account] = usePersisted<string>("account", "all")

  const books = useMemo((): Books | null => {
    if (!transactions.data || !categories.data) return null
    const all = transactions.data
    const accounts = accountList.data ?? []
    const txs = account === "all" || !accounts.some(item => item.key === account) ? all
      : all.filter(tx => tx.account_iban === account)
    const balanceAccounts = new Set(accounts.length
      ? accounts.filter(item => item.has_balance).map(item => item.key)
      : all.filter(tx => tx.balance_cents != null).map(tx => tx.account_iban))
    const ids = new Set(txs.map(tx => tx.id))
    const series = (recurring.data ?? []).filter(item => item.transaction_ids.some(id => ids.has(id)))
    return {
      txs, accounts, balanceAccounts, categories: categories.data, ledger: makeLedger(categories.data), recurring: series,
      earliest: txs.at(-1)?.booking_date ?? "", latest: txs[0]?.booking_date ?? "",
    }
  }, [transactions.data, categories.data, recurring.data, accountList.data, account])

  const failed = transactions.error ?? categories.error
  return {
    books, error: failed,
    loading: transactions.isPending || categories.isPending,
    retry: () => { void transactions.refetch(); void categories.refetch() },
  }
}
