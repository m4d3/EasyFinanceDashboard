/** Named transaction views: a filter, its sort, the account and a period, saved under a name and reopened later.
 *
 * Persistence: the browser storage of the app window (like the account and the period choices), under a key
 * that names the active database, so a view never leaks into another database. A view also stores category
 * names, not ids: ids are per database and an id that happens to exist in another database would select
 * unrelated bookings. Names are resolved when a view opens, and whatever no longer resolves is reported. */
import type { Account, Category, Transaction } from "@/api/generated"
import type { TxSearch } from "./filters"
import { addMonths } from "./period"
import { UNCATEGORISED } from "./stats"

/** Fixed dates stay as saved; a rolling period is the last `months` months up to the newest booking of the
 * view's account, so it advances when a later month is imported. */
export type ViewPeriod = { kind: "fixed"; from?: string; to?: string } | { kind: "rolling"; months: number }

export const MAX_ROLLING_MONTHS = 120
export const MAX_NAME_LENGTH = 60
/** The sidebar's value for "every account". */
export const ALL_ACCOUNTS = "all"

export interface SavedView {
  id: string
  name: string
  /** The account key the sidebar was on, or ALL_ACCOUNTS. */
  account: string
  /** The account's name when saved, to tell the owner which account disappeared. */
  accountName: string
  period: ViewPeriod
  /** Category names; null stands for "no category". */
  categories?: (string | null)[]
  filter: Omit<TxSearch, "from" | "to" | "categories">
}

/** What the page knows about the active database when a view opens. */
export interface ViewContext {
  accounts: Account[]
  categories: Category[]
  tags: string[]
  /** Every booking, not narrowed to an account: a rolling period is anchored inside the view's own account. */
  txs: Transaction[]
}

export interface ResolvedView {
  search: TxSearch
  account: string
  /** What the view names but this database no longer has; the owner is told, never silently given a broader list. */
  missing: { account?: string; categories: string[]; tags: string[] }
}

/** The storage key of one database's views: the id the database was created with, which a move of its file keeps. */
export const viewsKey = (info: { database_id: string }) => `views.${info.database_id}`

/** The key views were stored under before databases had an id; the folder and file name told them apart, so a
 * move of the file lost them. */
const legacyViewsKey = (info: { data_folder: string; database_file: string }) => `views.${info.data_folder}|${info.database_file}`

/** Moves the views saved under the old folder|file key to the database's id key, once: the old entry is removed
 * so a different database later placed at that path does not inherit them, and an id key that already holds
 * views is never overwritten. Views of an earlier folder cannot be found again, as the old path is not kept.
 * `storage` and `name` are the browser storage and its key prefix, passed in so this stays testable. */
export function adoptLegacyViews(storage: Pick<Storage, "getItem" | "setItem" | "removeItem">, name: (key: string) => string,
  info: { database_id: string; data_folder: string; database_file: string }): void {
  const legacy = name(legacyViewsKey(info))
  const saved = storage.getItem(legacy)
  if (saved === null || storage.getItem(name(viewsKey(info))) !== null) return
  storage.setItem(name(viewsKey(info)), saved)
  storage.removeItem(legacy)
}

export function captureView(id: string, name: string, search: TxSearch, account: string, period: ViewPeriod,
  context: Pick<ViewContext, "accounts" | "categories">): SavedView {
  const { from, to, categories, ...filter } = search
  const names = categories?.map(chosen => chosen === UNCATEGORISED ? null : context.categories.find(item => item.id === chosen)?.name)
    .filter((entry): entry is string | null => entry !== undefined)
  return {
    id, name: name.trim(), account, accountName: context.accounts.find(item => item.key === account)?.name ?? "",
    period: period.kind === "fixed" ? { kind: "fixed", from, to } : period,
    categories: names?.length ? names : undefined,
    filter: Object.fromEntries(Object.entries(filter).filter(([, value]) => value !== undefined)),
  }
}

/** The key of the account the view's account is now: itself while it exists, else the one account a reimport moved
 * its bookings to (an assigned CSV layout gets an account of its own); undefined when it is gone or split over several. */
function currentAccount(key: string, accounts: Account[]): string | undefined {
  if (key === ALL_ACCOUNTS || accounts.some(item => item.key === key)) return key
  const movedTo = accounts.filter(item => item.moved_from?.includes(key))
  return movedTo.length === 1 ? movedTo[0].key : undefined
}

export function resolveView(view: SavedView, context: ViewContext): ResolvedView {
  const missing: ResolvedView["missing"] = { categories: [], tags: [] }
  const current = currentAccount(view.account, context.accounts)
  if (current === undefined) missing.account = view.accountName || view.account
  const account = current ?? ALL_ACCOUNTS

  const ids: number[] = []
  for (const name of view.categories ?? []) {
    if (name === null) { ids.push(UNCATEGORISED); continue }
    const found = context.categories.find(item => item.name === name)
    if (found) ids.push(found.id)
    else missing.categories.push(name)
  }
  // A tag nobody carries stays in the filter: the list then comes up empty, which is the truthful answer.
  missing.tags = (view.filter.tags ?? []).filter(tag => !context.tags.includes(tag))

  return { search: { ...view.filter, ...resolvePeriod(view.period, account, context.txs), categories: ids.length ? ids : undefined }, account, missing }
}

function resolvePeriod(period: ViewPeriod, account: string, txs: Transaction[]): Pick<TxSearch, "from" | "to"> {
  if (period.kind === "fixed") return { from: period.from, to: period.to }
  const latest = txs.reduce((newest, tx) => (account === ALL_ACCOUNTS || tx.account_iban === account) && tx.booking_date > newest ? tx.booking_date : newest, "")
  // Nothing booked in the account yet: no bound, rather than a period around an invented date.
  return latest ? { from: addMonths(latest, 1 - period.months), to: latest } : {}
}

/** Why `name` cannot be used for a view, or null. A name is unique ignoring case, except for the view being renamed. */
export function nameProblem(views: SavedView[], name: string, renaming?: string): "empty" | "tooLong" | "taken" | null {
  const clean = name.trim()
  if (!clean) return "empty"
  if (clean.length > MAX_NAME_LENGTH) return "tooLong"
  return views.some(view => view.id !== renaming && view.name.toLocaleLowerCase() === clean.toLocaleLowerCase()) ? "taken" : null
}

export const renameView = (views: SavedView[], id: string, name: string) => views.map(view => view.id === id ? { ...view, name: name.trim() } : view)
export const removeView = (views: SavedView[], id: string) => views.filter(view => view.id !== id)

/** The views in stored text, tolerating a damaged entry: whatever is not a well-formed view is dropped. */
export function parseViews(value: unknown): SavedView[] {
  if (!Array.isArray(value)) return []
  return value.filter((view): view is SavedView => {
    const period = (view as SavedView | null)?.period
    return typeof view?.id === "string" && typeof view.name === "string" && typeof view.account === "string"
      && typeof view.filter === "object" && view.filter !== null
      && (period?.kind === "fixed" || (period?.kind === "rolling" && Number.isInteger(period.months) && period.months >= 1 && period.months <= MAX_ROLLING_MONTHS))
  })
}
