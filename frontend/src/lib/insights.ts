/** Plain-language observations for the overview. Pure: bookings in, sentences out. */
import type { RecurringSeries, Transaction } from "@/api/generated"
import type { TxSearch } from "./filters"
import { formatDate, money, percent, plural } from "./format"
import { type Range, previousRange } from "./period"
import { type Ledger, UNCATEGORISED, categoryOf, counted, countsAsRecurring, inRange, payeeOf, spendingByCategory, totals } from "./stats"

export interface Insight {
  tone: "good" | "warn" | "info"
  title: string
  detail: string
  /** Search for the transactions page that shows the bookings behind the insight. */
  search?: TxSearch
}

// Changes smaller than this are noise for a household budget (one restaurant visit).
const MEANINGFUL_SHARE = 0.1
const MEANINGFUL_CENTS = 5000

export function buildInsights(all: Transaction[], range: Range, ledger: Ledger, recurring: RecurringSeries[]): Insight[] {
  const current = inRange(all, range)
  const previous = previousRange(range)
  const before = inRange(all, previous)
  const insights: Insight[] = []
  const now = totals(current, ledger)
  const then = totals(before, ledger)

  if (now.savingsRate !== null) {
    insights.push(now.net >= 0
      ? { tone: "good", title: `You kept ${percent(now.savingsRate)} of your income`,
          detail: `${money(now.net)} more came in than went out in this period.` }
      : { tone: "warn", title: `You spent ${money(-now.net)} more than you earned`,
          detail: "Check the biggest categories below for where the gap comes from." })
  }

  if (before.length && then.spending > 0) {
    const change = (now.spending - then.spending) / then.spending
    if (Math.abs(change) >= MEANINGFUL_SHARE && Math.abs(now.spending - then.spending) >= MEANINGFUL_CENTS) {
      insights.push({ tone: change > 0 ? "warn" : "good",
        title: `Spending ${change > 0 ? "up" : "down"} ${percent(Math.abs(change))} on the previous period`,
        detail: `${money(now.spending)} now against ${money(then.spending)} from ${formatDate(previous.from, "medium")} to ${formatDate(previous.to, "medium")}.` })
    }
    const earlier = new Map(spendingByCategory(before, ledger).map(item => [item.id, item.amount]))
    const jumps = spendingByCategory(current, ledger)
      .map(item => ({ item, delta: item.amount - (earlier.get(item.id) ?? 0) }))
      .filter(({ item, delta }) => item.id !== UNCATEGORISED && delta >= MEANINGFUL_CENTS)
      .sort((a, b) => b.delta - a.delta)
    if (jumps[0]) {
      const { item, delta } = jumps[0]
      insights.push({ tone: "info", title: `${item.name} grew the most: +${money(delta)}`,
        detail: `${money(item.amount)} this period across ${plural(item.count, "booking")}.`,
        search: { categories: [item.id], from: range.from, to: range.to } })
    }
  }

  const largest = current.filter(tx => tx.amount_cents < 0 && counted(tx, ledger))
    .sort((a, b) => a.amount_cents - b.amount_cents)[0]
  if (largest) {
    insights.push({ tone: "info", title: `Largest payment: ${money(-largest.amount_cents)} to ${payeeOf(largest)}`,
      detail: `${formatDate(largest.booking_date, "medium")} · ${categoryOf(largest.category_id, ledger).name}`,
      search: { q: payeeOf(largest), from: largest.booking_date, to: largest.booking_date } })
  }

  const live = recurring.filter(series => countsAsRecurring(series, ledger))
  const raised = live.filter(series => series.direction === "out" && (series.price_change_pct ?? 0) > 0)
  for (const series of raised.slice(0, 2)) {
    insights.push({ tone: "warn", title: `${series.name} got ${series.price_change_pct}% more expensive`,
      detail: `Now ${money(-series.typical_amount_cents)} ${series.cadence}, ${money(-series.yearly_amount_cents)} a year.`,
      search: { q: series.name } })
  }
  const fresh = live.filter(series => series.direction === "out" && series.first_date >= range.from)
  if (fresh.length) {
    insights.push({ tone: "info", title: `${plural(fresh.length, "new recurring payment")} started`,
      detail: fresh.slice(0, 3).map(series => `${series.name} (${money(-series.typical_amount_cents)} ${series.cadence})`).join(", ") })
  }

  const frequent = new Map<string, { count: number; amount: number }>()
  for (const tx of current) {
    if (tx.amount_cents >= 0 || !counted(tx, ledger)) continue
    const entry = frequent.get(payeeOf(tx)) ?? { count: 0, amount: 0 }
    entry.count += 1
    entry.amount -= tx.amount_cents
    frequent.set(payeeOf(tx), entry)
  }
  const [regular] = [...frequent].sort((a, b) => b[1].count - a[1].count)
  if (regular && regular[1].count >= 5) {
    insights.push({ tone: "info", title: `Most visits: ${regular[0]}, ${plural(regular[1].count, "time")}`,
      detail: `${money(regular[1].amount)} in total, ${money(regular[1].amount / regular[1].count)} on average.`,
      search: { q: regular[0], from: range.from, to: range.to } })
  }

  const open = current.filter(tx => tx.category_id == null).length
  if (open) {
    insights.push({ tone: "warn", title: `${plural(open, "booking")} without a category`,
      detail: "Sort them once and create a rule so future imports sort themselves.",
      search: { uncategorised: true, from: range.from, to: range.to } })
  }
  return insights
}
