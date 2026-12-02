/** The transactions page's filter lives in the URL (#/transactions?q=...), so any
 * chart, insight or recurring payment can link straight to the bookings behind it. */
import type { RecurringSeries, Transaction } from "@/api/generated"
import { UNCATEGORISED } from "./stats"

export interface TxSearch {
  q?: string
  from?: string
  to?: string
  categories?: number[]
  tags?: string[]
  direction?: "in" | "out"
  /** Absolute amount bounds in whole currency units. */
  min?: number
  max?: number
  uncategorised?: boolean
  /** A recurring series key, or "any" for every booking that belongs to one. */
  recurring?: string
  /** Column the list is ordered by; absent means newest first. */
  sort?: SortKey
  order?: "asc" | "desc"
}

export const sortKeys = ["date", "payee", "category", "amount"] as const
export type SortKey = (typeof sortKeys)[number]
/** First click on a column: newest dates, A–Z names, and the largest payments (most negative) first. */
export const firstOrder: Record<SortKey, "asc" | "desc"> = { date: "desc", payee: "asc", category: "asc", amount: "asc" }

const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true })

/** Order bookings by one column; ties fall back to newest first so the order is stable. */
export function sortRows(txs: Transaction[], search: TxSearch, categoryName: (id: number | null) => string, payee: (tx: Transaction) => string) {
  const key = search.sort ?? "date"
  const direction = (search.order ?? firstOrder[key]) === "asc" ? 1 : -1
  const newest = (a: Transaction, b: Transaction) => b.booking_date.localeCompare(a.booking_date) || b.id - a.id
  const compare: Record<SortKey, (a: Transaction, b: Transaction) => number> = {
    date: (a, b) => a.booking_date.localeCompare(b.booking_date) || a.id - b.id,
    payee: (a, b) => collator.compare(payee(a), payee(b)),
    category: (a, b) => collator.compare(categoryName(a.category_id), categoryName(b.category_id)),
    amount: (a, b) => a.amount_cents - b.amount_cents,
  }
  return [...txs].sort((a, b) => direction * compare[key](a, b) || newest(a, b))
}

const isoDate = (value: unknown) => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : undefined
const number = (value: unknown) => {
  const parsed = typeof value === "number" ? value : typeof value === "string" && value !== "" ? Number(value) : NaN
  return Number.isFinite(parsed) ? parsed : undefined
}
const list = (value: unknown) => value === undefined ? [] : Array.isArray(value) ? value : [value]

export function parseSearch(raw: Record<string, unknown>): TxSearch {
  const categories = list(raw.categories).map(number).filter((id): id is number => id !== undefined)
  const tags = list(raw.tags).filter((tag): tag is string => typeof tag === "string")
  return {
    q: typeof raw.q === "string" && raw.q ? raw.q : undefined,
    from: isoDate(raw.from), to: isoDate(raw.to),
    categories: categories.length ? categories : undefined,
    tags: tags.length ? tags : undefined,
    direction: raw.direction === "in" || raw.direction === "out" ? raw.direction : undefined,
    min: number(raw.min), max: number(raw.max),
    uncategorised: raw.uncategorised === true || raw.uncategorised === "true" ? true : undefined,
    recurring: typeof raw.recurring === "string" && raw.recurring ? raw.recurring : undefined,
    sort: sortKeys.includes(raw.sort as SortKey) ? raw.sort as SortKey : undefined,
    order: raw.order === "asc" || raw.order === "desc" ? raw.order : undefined,
  }
}

function haystack(tx: Transaction) {
  return [tx.counterparty, tx.purpose, tx.booking_text, tx.note, tx.counterparty_iban, tx.bank_note,
    ...tx.tags, (Math.abs(tx.amount_cents) / 100).toFixed(2).replace(".", ","),
    (Math.abs(tx.amount_cents) / 100).toFixed(2)].join(" \u0000 ").toLowerCase()
}

const haystacks = new WeakMap<Transaction, string>()

export function applySearch(txs: Transaction[], search: TxSearch, recurring: RecurringSeries[] = []) {
  // Every word must appear somewhere, in any order: "rewe 12,99" finds that one receipt.
  const words = (search.q ?? "").toLowerCase().split(/\s+/).filter(Boolean)
  const categories = search.categories ? new Set(search.categories) : null
  const members = search.recurring ? new Set(recurring
    .filter(series => search.recurring === "any" ? series.status !== "ignored" : series.key === search.recurring)
    .flatMap(series => series.transaction_ids)) : null
  return txs.filter(tx => {
    if (search.from && tx.booking_date < search.from) return false
    if (search.to && tx.booking_date > search.to) return false
    if (search.direction === "in" && tx.amount_cents <= 0) return false
    if (search.direction === "out" && tx.amount_cents >= 0) return false
    const amount = Math.abs(tx.amount_cents) / 100
    if (search.min !== undefined && amount < search.min) return false
    if (search.max !== undefined && amount > search.max) return false
    if (search.uncategorised && tx.category_id != null) return false
    if (categories && !categories.has(tx.category_id ?? UNCATEGORISED)) return false
    if (search.tags && !search.tags.every(tag => tx.tags.includes(tag))) return false
    if (members && !members.has(tx.id)) return false
    if (words.length) {
      let text = haystacks.get(tx)
      if (text === undefined) haystacks.set(tx, text = haystack(tx))
      if (!words.every(word => text!.includes(word))) return false
    }
    return true
  })
}
