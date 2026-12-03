import { useMemo } from "react"
import { Link } from "@tanstack/react-router"
import { Card, Dot } from "@/components/ui"
import { t as translate, useT } from "@/i18n"
import type { Books } from "@/lib/books"
import { formatDate, money } from "@/lib/format"
import { monthEnd } from "@/lib/period"
import { contributingSearch, monthCoverage, monthOverMonth } from "@/lib/spendingChange"

/** The one-line verdict over all categories: the amount without a sign, the direction in words. */
export function netChangeText(change: number) {
  if (change > 0) return translate("periods.change.netIncrease", { amount: money(change) })
  if (change < 0) return translate("periods.change.netDecrease", { amount: money(-change) })
  return translate("periods.change.netNone")
}

/** Why no comparison is shown: no earlier month imported, or `previous` holds no booking. */
export function unavailableText(previous: string | null) {
  return previous
    ? translate("periods.change.unavailableEmpty", { month: formatDate(`${previous}-01`, "monthLong") })
    : translate("periods.change.unavailableFirst")
}

/** A month's name, with the days the import covers when it starts or ends inside the month. */
export function periodLabel(month: string, earliest: string, latest: string) {
  const name = formatDate(`${month}-01`, "monthLong")
  const coverage = monthCoverage(month, earliest, latest)
  return coverage.partial
    ? translate("periods.change.partial", { month: name, from: formatDate(coverage.from, "day"), to: formatDate(coverage.to, "day") })
    : name
}

/** The account the page is narrowed to, by name, or "All accounts". */
export function scopeName(books: Pick<Books, "scope" | "accounts">) {
  return books.scope ? books.accounts.find(item => item.key === books.scope)?.name ?? books.scope : translate("account.all")
}

/** Month over month by category: what rose, what fell, and the bookings behind both figures. */
export function SpendingChangeCard({ books, month, previous }: { books: Books; month: string; previous: string | null }) {
  const t = useT()
  const { txs, ledger } = books
  const view = useMemo(() => monthOverMonth(txs, ledger, previous, month), [txs, ledger, month, previous])

  const title = t("periods.change.title")
  if (view.unavailable !== null || !previous) {
    return <Card title={title}><p className="faint">{unavailableText(previous)}</p></Card>
  }
  const { change } = view
  const widest = Math.max(1, ...change.rows.map(row => Math.abs(row.change)))
  const names = { [previous]: formatDate(`${previous}-01`, "month"), [month]: formatDate(`${month}-01`, "month") }
  // A figure links to the Transactions page, filtered to the bookings it adds up from.
  const figure = (row: { id: number; name: string }, which: string, amount: number) => {
    const text = t("periods.change.periodAmount", { period: names[which], amount: money(amount) })
    if (!amount) return <span>{text}</span>
    return <Link to="/transactions" className="btn small" search={contributingSearch(row.id, `${which}-01`, monthEnd(`${which}-01`))}>
      {text}<span className="sr-only"> {t("periods.drill.bookingsOf", { category: row.name })}</span></Link>
  }

  return <Card title={title} hint={t("periods.change.hint", {
    before: periodLabel(previous, books.earliest, books.latest), now: periodLabel(month, books.earliest, books.latest) })}>
    <p style={{ margin: "0 0 8px" }}>
      <strong>{netChangeText(change.change)}</strong>{" "}
      <span className="muted">{t("periods.change.totals", { before: money(change.before), now: money(change.now) })}</span>
    </p>
    {change.rows.length ? <ul className="rank-list" style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {change.rows.map(row => {
        const width = (Math.abs(row.change) / widest) * 50
        return <li key={row.id} className="rank">
          <span className="rank-name"><Dot color={row.color}/><span>{row.name}</span></span>
          <span className={`rank-value ${row.change > 0 ? "negative" : "positive"}`}>{money(row.change, { sign: true })}</span>
          {/* Bars grow from the middle: right for more spending, left for less; the signed label says the same. */}
          <span className="rank-bar" style={{ position: "relative", overflow: "visible" }} aria-hidden>
            <i style={{ position: "absolute", top: 0, left: row.change < 0 ? `${50 - width}%` : "50%", width: `${width}%`,
              background: row.change > 0 ? "var(--negative)" : "var(--positive)" }}/>
            <b style={{ position: "absolute", top: -3, bottom: -3, left: "50%", width: 1, background: "var(--foreground)" }}/>
          </span>
          <span className="rank-meta" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
            {figure(row, previous, row.before)}<span aria-hidden>→</span>{figure(row, month, row.now)}
          </span>
        </li>
      })}
    </ul> : <p className="faint">{t("periods.change.none")}</p>}
  </Card>
}
