/** Pure aggregations over bookings. Amounts stay in integer cents throughout.
 * "Spending" is positive cents of outflow; categories flagged `excluded`
 * (own-account transfers, savings) never count as income or spending. Category figures read a split
 * booking's parts (`categoryPieces`); balances read every booking whole. */
import type { Category, RecurringSeries, Transaction } from "@/api/generated"
import { t } from "@/i18n"
import { categoryLabel, groupLabels } from "./categoryNames"
import { daysBetween } from "./format"
import type { Range } from "./period"
import { monthOf } from "./period"
import { anyCategory, categoryPieces, isSplit } from "./split"

export const UNCATEGORISED = -1
/** Looked up per call, not stored: the name must follow the language current when it is shown. */
const noCategory = () => ({ name: t("lib.category.uncategorised"), color: "#8a8f98", group: t("lib.category.uncategorised") })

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

const excludedCategory = (id: number | null, ledger: Ledger) => id != null && ledger.excluded.has(id)

/** A split booking counts while any of its parts sits in a counted category. */
export const counted = (tx: Transaction, ledger: Ledger) =>
  inEuro(tx) && anyCategory(tx, id => !excludedCategory(id, ledger))

/** Bookings left out of every total because of their currency, per currency code. */
export function foreignCurrencies(txs: Transaction[]) {
  const counts = new Map<string, number>()
  for (const tx of txs) if (!inEuro(tx)) counts.set(tx.currency, (counts.get(tx.currency) ?? 0) + 1)
  return counts
}

export const inRange = (txs: Transaction[], range: Range) =>
  txs.filter(tx => tx.booking_date >= range.from && tx.booking_date <= range.to)

/** A booking's category as pages show it: `name` is the label in the current language (categoryLabel). */
export function categoryOf(id: number | null | undefined, ledger: Ledger) {
  const category = id == null ? undefined : ledger.categories.get(id)
  if (!category) return { id: UNCATEGORISED, ...noCategory(), excluded: false, transaction_count: 0 }
  return { ...category, name: categoryLabel(category) }
}

/** The category a booking is summed under. An id missing from the category list (deleted, or
 * from a stale cache) joins Uncategorised, so it can never appear as a second "Uncategorised". */
export function bucketOf(tx: Transaction, ledger: Ledger) {
  return tx.category_id != null && ledger.categories.has(tx.category_id) ? tx.category_id : UNCATEGORISED
}

export interface Totals { income: number; spending: number; net: number; savingsRate: number | null; count: number }

/** THE definition of spending and income: refunds are netted. A category's money in lowers its own
 * spending; one that took in more than it spent counts zero spending and its surplus as income.
 * Uncategorised money in and out are unrelated, so its outflow is spending and its inflow income.
 * Everything that shows a total or a category figure derives from this, so the categories always add
 * up to the total (`spendingByCategory` and `incomeByCategory` rank the same sums). */
export function totals(txs: Transaction[], ledger: Ledger): Totals {
  let income = 0
  let spending = 0
  // Bookings, not category entries: a split booking sits in several categories but is one booking.
  const count = txs.filter(tx => counted(tx, ledger)).length
  for (const [id, sum] of netByCategory(txs, ledger)) {
    if (id === UNCATEGORISED) {
      income += sum.inflow
      spending += sum.outflow
    } else if (sum.amount < 0) spending -= sum.amount
    else income += sum.amount
  }
  return { income, spending, net: income - spending, savingsRate: income > 0 ? (income - spending) / income : null, count }
}

export interface MonthFlow { month: string; income: number; spending: number; net: number }

export function monthlyFlow(txs: Transaction[], ledger: Ledger, months: string[]): MonthFlow[] {
  const perMonth = new Map(months.map((month): [string, Transaction[]] => [month, []]))
  for (const tx of txs) perMonth.get(monthOf(tx.booking_date))?.push(tx)
  return [...perMonth].map(([month, items]) => {
    const { income, spending, net } = totals(items, ledger)
    return { month, income, spending, net }
  })
}

/** Average spending per OBSERVED month: one with a counted booking, income-only ones included
 * (a month that earned but spent nothing is a real zero). Months without any booking, such as
 * ones after the newest import, stay out of the divisor. */
export function monthlyAverage(flows: MonthFlow[]) {
  const observed = flows.filter(flow => flow.income > 0 || flow.spending > 0)
  return { average: average(observed.map(flow => flow.spending)), months: observed.length }
}

/** One category's sum. `name` and `group` are labels in the current language, so byGroup joins two
 * stored groups that read the same. */
export interface CategoryAmount {
  id: number; name: string; color: string; group: string; amount: number; count: number; share: number
}

/** Net amount per category; refunds reduce their category's spending. A split booking adds each part
 * to the part's category. */
function netByCategory(txs: Transaction[], ledger: Ledger) {
  const sums = new Map<number, { amount: number; count: number; inflow: number; outflow: number }>()
  for (const tx of categoryPieces(txs)) {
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
  const groupLabel = groupLabels(ledger.categories.values())
  return entries.filter(([, amount]) => amount > 0).map(([id, amount, count]) => {
    const category = categoryOf(id, ledger)
    return { id, name: category.name, color: category.color, group: groupLabel(category.group), amount, count,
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

export const payeeOf = (tx: Transaction) => tx.counterparty || tx.booking_text || t("lib.payee.unknown")

/** The biggest expenses, largest first, as category figures read them: a split booking offers one piece per
 * category it names with that category's amount, and a piece in an excluded category drops out. */
export function largestExpenses(txs: Transaction[], ledger: Ledger, limit: number) {
  return categoryPieces(txs).filter(tx => tx.amount_cents < 0 && counted(tx, ledger))
    .sort((a, b) => a.amount_cents - b.amount_cents).slice(0, limit)
}

/** A list key for one of largestExpenses' entries: the pieces of a split booking share its id, and
 * categoryPieces gives each category one piece, so the id with the category tells them apart. */
export const pieceKey = (tx: Transaction) => `${tx.id}:${tx.category_id ?? "none"}`

/** What each payee was paid in counted categories, and by how many bookings. A booking counts once, whole or
 * split; of a split booking only the parts in counted categories add to the amount, so its transfer part is no
 * payment to the payee and a booking left with no counted part is no payment at all. */
export function payeeTotals(txs: Transaction[], ledger: Ledger) {
  const payees = new Map<string, { name: string; amount: number; count: number }>()
  for (const tx of txs) {
    if (tx.amount_cents >= 0 || !inEuro(tx)) continue
    // Only the parts in counted categories: a split booking's transfer part is no payment to the payee.
    const paid = !isSplit(tx) ? (excludedCategory(tx.category_id, ledger) ? 0 : -tx.amount_cents)
      : tx.splits!.reduce((sum, part) => excludedCategory(part.category_id, ledger) ? sum : sum - part.amount_cents, 0)
    if (paid <= 0) continue
    const name = payeeOf(tx)
    const entry = payees.get(name) ?? { name, amount: 0, count: 0 }
    entry.amount += paid
    entry.count += 1
    payees.set(name, entry)
  }
  return [...payees.values()]
}

export const topPayees = (txs: Transaction[], ledger: Ledger, limit = 8) =>
  payeeTotals(txs, ledger).sort((a, b) => b.amount - a.amount).slice(0, limit)

/** A day's summed closing balance in cents; `null` when no account's evidence determines it. */
export type BalancePoint = [string, number | null]

/** End-of-day balance per account, summed over accounts.
 * Exports list bookings of one day in no reliable order, so the day's last booking
 * is found by its balance: no other booking that day continues from it. When every booking
 * continues another (a +10 and a -10 that day), the order cannot tell, so the balance carried in
 * from the day before decides; with none to lean on the day is unknown (`null`), never zero. */
export function balanceSeries(txs: Transaction[]): BalancePoint[] {
  const byAccount = new Map<string, Map<string, Transaction[]>>()
  for (const tx of txs) {
    if (!inEuro(tx)) continue
    const days = byAccount.get(tx.account_iban) ?? new Map<string, Transaction[]>()
    const day = days.get(tx.booking_date)
    if (day) day.push(tx)
    else days.set(tx.booking_date, [tx])
    byAccount.set(tx.account_iban, days)
  }
  const perAccount: Map<string, number | null>[] = []
  for (const days of byAccount.values()) {
    const closing = new Map<string, number | null>()
    const sorted = [...days.keys()].sort()
    // Before the first known balance nothing says what the account held, so it starts unknown.
    let running: number | null = null
    for (const day of sorted) {
      const bookings = days.get(day)!
      const carried: number | null = running === null ? null : running + bookings.reduce((sum, tx) => sum + tx.amount_cents, 0)
      const withBalance = bookings.filter(tx => tx.balance_cents != null)
      const last = withBalance.find(candidate => !withBalance.some(other =>
        other !== candidate && other.balance_cents === candidate.balance_cents! + other.amount_cents))
      if (last) running = last.balance_cents!
      else if (withBalance.length) {
        // A cycle: the carried balance picks the booking it ends on, or every one agrees.
        const ends = new Set(withBalance.map(tx => tx.balance_cents))
        running = carried !== null && ends.has(carried) ? carried : ends.size === 1 ? withBalance[0].balance_cents! : null
      } else running = carried // a day without a balance continues from the one before
      closing.set(day, running)
    }
    perAccount.push(closing)
  }
  const allDays = [...new Set(perAccount.flatMap(map => [...map.keys()]))].sort()
  // An account that has not booked yet contributes nothing: what it held before its export starts is
  // unknown, so the sum covers the started accounts (the chart shows that account's arrival as a
  // step; `periodBalance` refuses to call that step a change). `null` = a started account is unknown.
  const current = perAccount.map((): number | null | undefined => undefined)
  return allDays.map((day): BalancePoint => {
    perAccount.forEach((map, index) => { if (map.has(day)) current[index] = map.get(day)! })
    // One unknown account makes the total unknown: counting it as zero would draw a false dip.
    const started = current.filter(value => value !== undefined)
    return [day, started.includes(null) ? null : started.reduce<number>((sum, value) => sum + value!, 0)]
  })
}

/** The balance card's figures for a period: where the money stands at its end, and the change
 * from the balance just BEFORE it (so the first day's movements count). `series` is every day's
 * balance, `txs` the bookings behind it. A period reaching back to the first booking opens at that
 * day's closing balance less its movements. An account whose first booking falls after that opening
 * brings a balance the series cannot tell from a deposit, so the change is unknown (`null`) rather than
 * a false rise by its whole balance. `null` = unknown; `closing` undefined = no bookings yet. */
export function periodBalance(series: BalancePoint[], txs: Transaction[], range: Range) {
  const closing = series.filter(([day]) => day <= range.to).at(-1)?.[1]
  if (closing === undefined) return { closing: undefined, change: null }
  const before = series.filter(([day]) => day < range.from).at(-1)
  const openingDay = before ? before[0] : series[0][0]
  let opening: number | null
  if (before) opening = before[1]
  else {
    const firstClosing = series[0][1]
    const moved = txs.filter(tx => inEuro(tx) && tx.booking_date === openingDay).reduce((sum, tx) => sum + tx.amount_cents, 0)
    opening = firstClosing === null ? null : firstClosing - moved
  }
  const firstBooking = new Map<string, string>()
  for (const tx of txs) {
    if (!inEuro(tx)) continue
    const seen = firstBooking.get(tx.account_iban)
    if (seen === undefined || tx.booking_date < seen) firstBooking.set(tx.account_iban, tx.booking_date)
  }
  const joinedLater = [...firstBooking.values()].some(day => day > openingDay && day <= range.to)
  return { closing, change: closing === null || opening === null || joinedLater ? null : closing - opening }
}

/** The categories that are spending under `totals`' definition: those whose money in and out nets
 * below zero. A categorised booking only counts toward daily spending inside one of them, so a salary
 * (a category that nets money in) is income, never a negative spend. */
const spendingCategories = (txs: Transaction[], ledger: Ledger) =>
  new Set([...netByCategory(txs, ledger)].filter(([, sum]) => sum.amount < 0).map(([id]) => id))

/** What a booking adds to spending on its day: a payment out its amount, a refund into a spending
 * category its negative. Uncategorised money in is not a refund of anything, and money into a
 * category that nets in is income, so both add nothing. */
const spentBy = (tx: Transaction, ledger: Ledger, spending: Set<number>) => {
  const id = bucketOf(tx, ledger)
  if (id === UNCATEGORISED) return tx.amount_cents < 0 ? -tx.amount_cents : 0
  return spending.has(id) ? -tx.amount_cents : 0
}

/** Spending per day with refunds netted; a day whose refunds exceed its payments reads zero. */
export function dailySpending(txs: Transaction[], ledger: Ledger) {
  const days = new Map<string, number>()
  const spending = spendingCategories(txs, ledger)
  for (const tx of categoryPieces(txs)) {
    if (!counted(tx, ledger)) continue
    days.set(tx.booking_date, (days.get(tx.booking_date) ?? 0) + spentBy(tx, ledger, spending))
  }
  for (const [day, cents] of days) if (cents <= 0) days.delete(day)
  return days
}

/** Running spending by day of month (index 0 = day 1), over `days` days. A longer month drawn on a
 * shorter month's axis folds its last days into the final one, so its line still ends at its total. */
export function cumulativeSpending(txs: Transaction[], ledger: Ledger, month: string, days: number) {
  const daily = new Array<number>(days).fill(0)
  const inMonth = txs.filter(tx => monthOf(tx.booking_date) === month)
  const spending = spendingCategories(inMonth, ledger)
  for (const tx of categoryPieces(inMonth)) {
    if (!counted(tx, ledger)) continue
    daily[Math.min(Number(tx.booking_date.slice(8)), days) - 1] += spentBy(tx, ledger, spending)
  }
  let sum = 0
  return daily.map(value => (sum += value))
}

/** Spending per category per month: rows keyed by category id, one column per month. */
export function categoryMonthMatrix(txs: Transaction[], ledger: Ledger, months: string[]) {
  const column = new Map(months.map((month, index) => [month, index]))
  const rows = new Map<number, number[]>()
  for (const tx of categoryPieces(txs)) {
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

/** A series counts towards fixed costs and regular income unless it ended, was ignored, is in another
 * currency (totals are euros, like `inEuro` for bookings), or sits in an excluded category: a credit
 * card bill paired as "Card settlement" would otherwise count the card's own subscriptions a second time. */
export const countsAsRecurring = (series: RecurringSeries, ledger: Ledger) =>
  series.active && series.status !== "ignored" && series.currency === "EUR"
  && (series.category_id == null || !ledger.excluded.has(series.category_id))

/** Payments expected within this many days of the newest booking count as "coming up". */
export const UPCOMING_DAYS = 35

/** Active, counted series due from `latest` (the newest booking day, not the machine date) through
 * UPCOMING_DAYS later, soonest first. A series already past due is not "coming up"; the recurring
 * list still shows how many days overdue it is. */
export function upcomingPayments(series: RecurringSeries[], latest: string) {
  return series.filter(item => {
    const days = daysBetween(latest, item.next_date)
    return item.active && item.status !== "ignored" && days >= 0 && days <= UPCOMING_DAYS
  }).sort((a, b) => a.next_date.localeCompare(b.next_date))
}

export function recurringSummary(series: RecurringSeries[], ledger: Ledger) {
  const live = series.filter(item => countsAsRecurring(item, ledger))
  const out = live.filter(item => item.direction === "out")
  const income = live.filter(item => item.direction === "in")
  return {
    // Subtracting keeps an empty list at +0: a negated empty sum is -0, which `money` prints as "-0,00 €".
    fixedMonthly: out.reduce((sum, item) => sum - monthlyEquivalent(item), 0),
    incomeMonthly: income.reduce((sum, item) => sum + monthlyEquivalent(item), 0),
    count: out.length,
    incomeCount: income.length,
  }
}

export function average(values: number[]) {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0
}
