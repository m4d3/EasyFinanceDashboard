/** Pure aggregations over bookings. Amounts stay in integer cents throughout.
 * "Spending" is positive cents of outflow; categories flagged `excluded`
 * (own-account transfers, savings) never count as income or spending. */
import type { Category, RecurringSeries, Transaction } from "@/api/generated"
import type { Range } from "./period"
import { monthOf } from "./period"

export const UNCATEGORISED = -1
const NO_CATEGORY = { name: "Uncategorised", color: "#8a8f98", group: "Uncategorised" }

export interface Ledger {
  categories: Map<number, Category>
  excluded: Set<number>
}

export function makeLedger(categories: Category[]): Ledger {
  return {
    categories: new Map(categories.map(category => [category.id, category])),
    excluded: new Set(categories.filter(category => category.excluded).map(category => category.id)),
  }
}

/** Amounts are summed and shown as euros, so a booking in another currency is listed but never added in. */
export const inEuro = (tx: Transaction) => tx.currency === "EUR"

export const counted = (tx: Transaction, ledger: Ledger) =>
  inEuro(tx) && (tx.category_id == null || !ledger.excluded.has(tx.category_id))

/** Bookings left out of every total because of their currency, per currency code. */
export function foreignCurrencies(txs: Transaction[]) {
  const counts = new Map<string, number>()
  for (const tx of txs) if (!inEuro(tx)) counts.set(tx.currency, (counts.get(tx.currency) ?? 0) + 1)
  return counts
}

export const inRange = (txs: Transaction[], range: Range) =>
  txs.filter(tx => tx.booking_date >= range.from && tx.booking_date <= range.to)

export function categoryOf(id: number | null | undefined, ledger: Ledger) {
  const category = id == null ? undefined : ledger.categories.get(id)
  return category ?? { id: UNCATEGORISED, ...NO_CATEGORY, excluded: false, transaction_count: 0 }
}

/** The category a booking is summed under. An id missing from the category list (deleted, or
 * from a stale cache) joins Uncategorised, so it can never appear as a second "Uncategorised". */
export function bucketOf(tx: Transaction, ledger: Ledger) {
  return tx.category_id != null && ledger.categories.has(tx.category_id) ? tx.category_id : UNCATEGORISED
}

export interface Totals { income: number; spending: number; net: number; savingsRate: number | null; count: number }

export function totals(txs: Transaction[], ledger: Ledger): Totals {
  let income = 0
  let spending = 0
  let count = 0
  for (const tx of txs) {
    if (!counted(tx, ledger)) continue
    count += 1
    if (tx.amount_cents > 0) income += tx.amount_cents
    else spending -= tx.amount_cents
  }
  return { income, spending, net: income - spending, savingsRate: income > 0 ? (income - spending) / income : null, count }
}

export interface MonthFlow { month: string; income: number; spending: number; net: number }

export function monthlyFlow(txs: Transaction[], ledger: Ledger, months: string[]): MonthFlow[] {
  const flows = new Map(months.map(month => [month, { month, income: 0, spending: 0, net: 0 }]))
  for (const tx of txs) {
    const flow = flows.get(monthOf(tx.booking_date))
    if (!flow || !counted(tx, ledger)) continue
    if (tx.amount_cents > 0) flow.income += tx.amount_cents
    else flow.spending -= tx.amount_cents
    flow.net += tx.amount_cents
  }
  return [...flows.values()]
}

export interface CategoryAmount {
  id: number; name: string; color: string; group: string; amount: number; count: number; share: number
}

/** Net amount per category; refunds reduce their category's spending. */
function netByCategory(txs: Transaction[], ledger: Ledger) {
  const sums = new Map<number, { amount: number; count: number; inflow: number; outflow: number }>()
  for (const tx of txs) {
    if (!counted(tx, ledger)) continue
    const id = bucketOf(tx, ledger)
    const entry = sums.get(id) ?? { amount: 0, count: 0, inflow: 0, outflow: 0 }
    entry.amount += tx.amount_cents
    entry.count += 1
    if (tx.amount_cents > 0) entry.inflow += tx.amount_cents
    else entry.outflow -= tx.amount_cents
    sums.set(id, entry)
  }
  return sums
}

function ranked(entries: [number, number, number][], ledger: Ledger): CategoryAmount[] {
  // Shares are of the positive side only; a category that netted money in is not part of spending.
  const total = entries.reduce((sum, [, amount]) => sum + Math.max(0, amount), 0)
  return entries.filter(([, amount]) => amount > 0).map(([id, amount, count]) => {
    const category = categoryOf(id, ledger)
    return { id, name: category.name, color: category.color, group: category.group, amount, count,
      share: total ? amount / total : 0 }
  }).sort((a, b) => b.amount - a.amount)
}

export function spendingByCategory(txs: Transaction[], ledger: Ledger): CategoryAmount[] {
  const entries = [...netByCategory(txs, ledger)].map(([id, sum]): [number, number, number] =>
    // Uncategorised money in and out are unrelated, so only its outflow counts as spending.
    [id, id === UNCATEGORISED ? sum.outflow : -sum.amount, sum.count])
  return ranked(entries, ledger)
}

export function incomeByCategory(txs: Transaction[], ledger: Ledger): CategoryAmount[] {
  const entries = [...netByCategory(txs, ledger)].map(([id, sum]): [number, number, number] =>
    [id, id === UNCATEGORISED ? sum.inflow : sum.amount, sum.count])
  return ranked(entries, ledger)
}

/** Categories summed per group, largest group first; each group keeps its categories in the given order. */
export function byGroup(amounts: CategoryAmount[]) {
  const groups = new Map<string, { group: string; amount: number; categories: CategoryAmount[] }>()
  for (const item of amounts) {
    const group = groups.get(item.group) ?? { group: item.group, amount: 0, categories: [] }
    group.amount += item.amount
    group.categories.push(item)
    groups.set(item.group, group)
  }
  return [...groups.values()].sort((a, b) => b.amount - a.amount)
}

export const payeeOf = (tx: Transaction) => tx.counterparty || tx.booking_text || "Unknown"

export function topPayees(txs: Transaction[], ledger: Ledger, limit = 8) {
  const payees = new Map<string, { name: string; amount: number; count: number }>()
  for (const tx of txs) {
    if (tx.amount_cents >= 0 || !counted(tx, ledger)) continue
    const name = payeeOf(tx)
    const entry = payees.get(name) ?? { name, amount: 0, count: 0 }
    entry.amount -= tx.amount_cents
    entry.count += 1
    payees.set(name, entry)
  }
  return [...payees.values()].sort((a, b) => b.amount - a.amount).slice(0, limit)
}

/** End-of-day balance per account, summed over accounts.
 * Exports list bookings of one day in no reliable order, so the day's last booking
 * is found by its balance: no other booking that day continues from it. */
export function balanceSeries(txs: Transaction[]): [string, number][] {
  const byAccount = new Map<string, Map<string, Transaction[]>>()
  for (const tx of txs) {
    if (!inEuro(tx)) continue
    const days = byAccount.get(tx.account_iban) ?? new Map<string, Transaction[]>()
    const day = days.get(tx.booking_date)
    if (day) day.push(tx)
    else days.set(tx.booking_date, [tx])
    byAccount.set(tx.account_iban, days)
  }
  const perAccount: Map<string, number>[] = []
  for (const days of byAccount.values()) {
    const closing = new Map<string, number>()
    const sorted = [...days.keys()].sort()
    let running = 0
    for (const day of sorted) {
      const bookings = days.get(day)!
      running += bookings.reduce((sum, tx) => sum + tx.amount_cents, 0)
      const withBalance = bookings.filter(tx => tx.balance_cents != null)
      const last = withBalance.find(candidate => !withBalance.some(other =>
        other !== candidate && other.balance_cents === candidate.balance_cents! + other.amount_cents))
      // A known closing balance replaces the running sum, so a day without one continues from it.
      if (last) running = last.balance_cents!
      closing.set(day, running)
    }
    perAccount.push(closing)
  }
  const allDays = [...new Set(perAccount.flatMap(map => [...map.keys()]))].sort()
  const current = perAccount.map(() => undefined as number | undefined)
  return allDays.map(day => {
    perAccount.forEach((map, index) => { if (map.has(day)) current[index] = map.get(day) })
    return [day, current.reduce<number>((sum, value) => sum + (value ?? 0), 0)]
  })
}

export function dailySpending(txs: Transaction[], ledger: Ledger) {
  const days = new Map<string, number>()
  for (const tx of txs) {
    if (tx.amount_cents >= 0 || !counted(tx, ledger)) continue
    days.set(tx.booking_date, (days.get(tx.booking_date) ?? 0) - tx.amount_cents)
  }
  return days
}

/** Running spending by day of month (index 0 = day 1), over `days` days. A longer month drawn on a
 * shorter month's axis folds its last days into the final one, so its line still ends at its total. */
export function cumulativeSpending(txs: Transaction[], ledger: Ledger, month: string, days: number) {
  const daily = new Array<number>(days).fill(0)
  for (const tx of txs) {
    if (monthOf(tx.booking_date) !== month || tx.amount_cents >= 0 || !counted(tx, ledger)) continue
    daily[Math.min(Number(tx.booking_date.slice(8)), days) - 1] -= tx.amount_cents
  }
  let sum = 0
  return daily.map(value => (sum += value))
}

/** Spending per category per month: rows keyed by category id, one column per month. */
export function categoryMonthMatrix(txs: Transaction[], ledger: Ledger, months: string[]) {
  const column = new Map(months.map((month, index) => [month, index]))
  const rows = new Map<number, number[]>()
  for (const tx of txs) {
    const index = column.get(monthOf(tx.booking_date))
    if (index === undefined || !counted(tx, ledger)) continue
    const id = bucketOf(tx, ledger)
    if (id === UNCATEGORISED && tx.amount_cents > 0) continue
    const row = rows.get(id) ?? new Array<number>(months.length).fill(0)
    row[index] -= tx.amount_cents
    rows.set(id, row)
  }
  return [...rows].filter(([, row]) => row.reduce((a, b) => a + b, 0) > 0)
    .map(([id, row]) => ({ category: categoryOf(id, ledger), row, total: row.reduce((a, b) => a + b, 0) }))
    .sort((a, b) => b.total - a.total)
}

export const monthlyEquivalent = (series: RecurringSeries) => series.yearly_amount_cents / 12

/** A series counts towards fixed costs and regular income unless it ended, was ignored, or sits in
 * an excluded category: a credit card bill paired as "Card settlement" would otherwise count the
 * card's own subscriptions a second time. */
export const countsAsRecurring = (series: RecurringSeries, ledger: Ledger) =>
  series.active && series.status !== "ignored" && (series.category_id == null || !ledger.excluded.has(series.category_id))

export function recurringSummary(series: RecurringSeries[], ledger: Ledger) {
  const live = series.filter(item => countsAsRecurring(item, ledger))
  const out = live.filter(item => item.direction === "out")
  const income = live.filter(item => item.direction === "in")
  return {
    fixedMonthly: -out.reduce((sum, item) => sum + monthlyEquivalent(item), 0),
    incomeMonthly: income.reduce((sum, item) => sum + monthlyEquivalent(item), 0),
    count: out.length,
    incomeCount: income.length,
  }
}

export function average(values: number[]) {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0
}
