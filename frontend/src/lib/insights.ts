/** Plain-language observations for the overview. Pure: bookings in, sentences out. */
import type { RecurringSeries, Transaction } from "@/api/generated"
import { t } from "@/i18n"
import type { TxSearch } from "./filters"
import { cadenceLabel, formatDate, money, percent } from "./format"
import { type Range, previousRange } from "./period"
import { isUncategorised } from "./split"
import { type Ledger, UNCATEGORISED, categoryOf, countsAsRecurring, inRange, largestExpenses, payeeOf, payeeTotals, spendingByCategory, totals } from "./stats"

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

/** `previous` is the stretch the figures compare with; pass the one the KPI cards use so both agree. */
export function buildInsights(all: Transaction[], range: Range, ledger: Ledger, recurring: RecurringSeries[],
  previous: Range = previousRange(range)): Insight[] {
  const current = inRange(all, range)
  const before = inRange(all, previous)
  const insights: Insight[] = []
  const now = totals(current, ledger)
  const then = totals(before, ledger)

  if (now.savingsRate !== null) {
    insights.push(now.net >= 0
      ? { tone: "good", title: t("lib.insight.kept.title", { share: percent(now.savingsRate) }),
          detail: t("lib.insight.kept.detail", { amount: money(now.net) }) }
      : { tone: "warn", title: t("lib.insight.overspent.title", { amount: money(-now.net) }),
          detail: t("lib.insight.overspent.detail") })
  }

  if (before.length && then.spending > 0) {
    const change = (now.spending - then.spending) / then.spending
    if (Math.abs(change) >= MEANINGFUL_SHARE && Math.abs(now.spending - then.spending) >= MEANINGFUL_CENTS) {
      insights.push({ tone: change > 0 ? "warn" : "good",
        title: t(change > 0 ? "lib.insight.spendingUp.title" : "lib.insight.spendingDown.title", { share: percent(Math.abs(change)) }),
        detail: t("lib.insight.spending.detail", { now: money(now.spending), before: money(then.spending),
          from: formatDate(previous.from, "medium"), to: formatDate(previous.to, "medium") }) })
    }
    const earlier = new Map(spendingByCategory(before, ledger).map(item => [item.id, item.amount]))
    const jumps = spendingByCategory(current, ledger)
      .map(item => ({ item, delta: item.amount - (earlier.get(item.id) ?? 0) }))
      .filter(({ item, delta }) => item.id !== UNCATEGORISED && delta >= MEANINGFUL_CENTS)
      .sort((a, b) => b.delta - a.delta)
    if (jumps[0]) {
      const { item, delta } = jumps[0]
      insights.push({ tone: "info", title: t("lib.insight.jump.title", { category: item.name, amount: money(delta) }),
        detail: t("lib.insight.jump.detail", { amount: money(item.amount), n: item.count }),
        search: { categories: [item.id], from: range.from, to: range.to } })
    }
  }

  const [largest] = largestExpenses(current, ledger, 1)
  if (largest) {
    insights.push({ tone: "info", title: t("lib.insight.largest.title", { amount: money(-largest.amount_cents), payee: payeeOf(largest) }),
      detail: t("lib.insight.largest.detail", { date: formatDate(largest.booking_date, "medium"), category: categoryOf(largest.category_id, ledger).name }),
      search: { q: payeeOf(largest), from: largest.booking_date, to: largest.booking_date } })
  }

  const live = recurring.filter(series => countsAsRecurring(series, ledger))
  const raised = live.filter(series => series.direction === "out" && (series.price_change_pct ?? 0) > 0)
  for (const series of raised.slice(0, 2)) {
    // The percentage goes in as text: a number would be rounded to 3 decimals and grouped by the locale.
    insights.push({ tone: "warn", title: t("lib.insight.priceRise.title", { name: series.name, percent: String(series.price_change_pct) }),
      detail: t("lib.insight.priceRise.detail", { amount: money(-series.typical_amount_cents), cadence: cadenceLabel(series.cadence), yearly: money(-series.yearly_amount_cents) }),
      search: { q: series.name } })
  }
  const fresh = live.filter(series => series.direction === "out"
    && series.first_date >= range.from && series.first_date <= range.to)
  if (fresh.length) {
    insights.push({ tone: "info", title: t("lib.insight.newRecurring.title", { n: fresh.length }),
      detail: fresh.slice(0, 3).map(series => t("lib.insight.newRecurring.item",
        { name: series.name, amount: money(-series.typical_amount_cents), cadence: cadenceLabel(series.cadence) })).join(", ") })
  }

  const [regular] = payeeTotals(current, ledger).sort((a, b) => b.count - a.count)
  if (regular && regular.count >= 5) {
    insights.push({ tone: "info", title: t("lib.insight.frequent.title", { payee: regular.name, n: regular.count }),
      detail: t("lib.insight.frequent.detail", { total: money(regular.amount), average: money(regular.amount / regular.count) }),
      search: { q: regular.name, from: range.from, to: range.to } })
  }

  const open = current.filter(isUncategorised).length
  if (open) {
    insights.push({ tone: "warn", title: t("lib.insight.open.title", { n: open }),
      detail: t("lib.insight.open.detail"),
      search: { uncategorised: true, from: range.from, to: range.to } })
  }
  return insights
}
