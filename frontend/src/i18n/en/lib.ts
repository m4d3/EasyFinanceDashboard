import type { Section } from "../types"

/** Text that lib/ builds for display: insights, the currency notice, account kinds, period presets, API errors. Keys start with "lib.". */
export const lib = {
  "lib.insight.kept.title": "You kept {share} of your income",
  "lib.insight.kept.detail": "{amount} more came in than went out in this period.",
  "lib.insight.overspent.title": "You spent {amount} more than you earned",
  "lib.insight.overspent.detail": "Check the biggest categories below for where the gap comes from.",
  "lib.insight.spendingUp.title": "Spending up {share} on the previous period",
  "lib.insight.spendingDown.title": "Spending down {share} on the previous period",
  "lib.insight.spending.detail": "{now} now against {before} from {from} to {to}.",
  "lib.insight.jump.title": "{category} grew the most: +{amount}",
  "lib.insight.jump.detail": {
    one: "{amount} this period across {n} booking.",
    other: "{amount} this period across {n} bookings.",
  },
  "lib.insight.largest.title": "Largest payment: {amount} to {payee}",
  "lib.insight.largest.detail": "{date} · {category}",
  "lib.insight.priceRise.title": "{name} got {percent}% more expensive",
  "lib.insight.priceRise.detail": "Now {amount} {cadence}, {yearly} a year.",
  "lib.insight.newRecurring.title": {
    one: "{n} new recurring payment started",
    other: "{n} new recurring payments started",
  },
  "lib.insight.newRecurring.item": "{name} ({amount} {cadence})",
  "lib.insight.frequent.title": {
    one: "Most visits: {payee}, {n} time",
    other: "Most visits: {payee}, {n} times",
  },
  "lib.insight.frequent.detail": "{total} in total, {average} on average.",
  "lib.insight.open.title": {
    one: "{n} booking without a category",
    other: "{n} bookings without a category",
  },
  "lib.insight.open.detail": "Sort them once and create a rule so future imports sort themselves.",

  "lib.currencyNotice": {
    one: "{n} booking in {currencies} is not included in these totals.",
    other: "{n} bookings in {currencies} are not included in these totals.",
  },

  "lib.kind.checking": "Checking",
  "lib.kind.savings": "Savings",
  "lib.kind.credit_card": "Credit card",
  "lib.kind.wallet": "Wallet",

  // Read in a badge and after an amount ("Now €12.99 monthly"), so each reads as an adverb.
  "lib.cadence.weekly": "weekly",
  "lib.cadence.biweekly": "every two weeks",
  "lib.cadence.monthly": "monthly",
  "lib.cadence.bimonthly": "every two months",
  "lib.cadence.quarterly": "quarterly",
  "lib.cadence.half-yearly": "half-yearly",
  "lib.cadence.yearly": "yearly",

  "lib.period.month": "This month",
  "lib.period.last-month": "Last month",
  "lib.period.3m": "3 months",
  "lib.period.6m": "6 months",
  "lib.period.12m": "12 months",
  "lib.period.ytd": "This year",
  "lib.period.last-year": "Last year",
  "lib.period.all": "All time",

  "lib.category.uncategorised": "Uncategorised",
  "lib.payee.unknown": "Unknown",

  "lib.error.input": "Input",
  "lib.error.invalidValue": "invalid value",
  "lib.error.serverDown": "The local app server is not answering. Restart Finance Dashboard.",
  "lib.error.requestFailed": "The request failed ({status}). Try again; restart the app if it keeps failing.",
} satisfies Section
