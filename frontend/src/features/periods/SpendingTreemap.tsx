import { useMemo } from "react"
import { Link } from "@tanstack/react-router"
import type { Transaction } from "@/api/generated"
import { treemapOption } from "@/components/charts"
import { EChart, type Palette } from "@/components/EChart"
import { Dot } from "@/components/ui"
import { t as translate, useT } from "@/i18n"
import { type Books, usePersisted } from "@/lib/books"
import { money, percent } from "@/lib/format"
import { contributingBookings, contributingSearch } from "@/lib/spendingChange"
import type { CategoryAmount } from "@/lib/stats"
import { spendingTree } from "@/lib/spendingTree"

/** A share to one decimal ("0.1%"), so a small category never reads as 0 %; a dash when the
 * period spent nothing and no share exists. */
export function shareText(share: number | null) {
  return share === null ? "–" : percent(share, 1)
}

/** The rows the table shows, in order: each group's subtotal, then its categories. */
export function tableRows(spending: CategoryAmount[]) {
  const { total, groups } = spendingTree(spending)
  const rows = groups.flatMap(group => [
    { kind: "group" as const, key: `group:${group.group}`, group: group.group, name: translate("periods.table.subtotal", { group: group.group }),
      amount: money(group.amount), share: shareText(group.share), id: null, color: null },
    ...group.leaves.map(leaf => ({ kind: "category" as const, key: `category:${leaf.id}`, group: group.group, name: leaf.name,
      amount: money(leaf.amount), share: shareText(leaf.share), id: leaf.id, color: leaf.color })),
  ])
  return { rows, total: money(total), share: shareText(total > 0 ? 1 : null) }
}

/** "Where the money went": the treemap, or the same figures as a table with each category's bookings. */
export function SpendingTreemap({ spending, bookings, books, period, range, label, empty, height, fill }:
  { spending: CategoryAmount[]; bookings: Transaction[]; books: Books; period: string; label: string; empty?: string
    /** The first and last day of the period `bookings` and `spending` cover. */
    range: { from: string; to: string }; height: number; fill?: boolean }) {
  const t = useT()
  // One choice for both pages: someone who reads tables wants them on the yearly page too.
  const [mode, setMode] = usePersisted<"chart" | "table">("periods.spendingView", "chart")
  const build = useMemo(() => (colors: Palette) => treemapOption(spending, colors), [spending])
  const table = useMemo(() => tableRows(spending), [spending])
  const counts = useMemo(() => new Map(spending.map(item => [item.id, contributingBookings(bookings, books.ledger, item.id)])),
    [spending, bookings, books.ledger])
  // The count links to the Transactions page filtered to those bookings; a category that netted money in
  // lists none (its spending reads zero), so it stays plain text rather than link to refunds alone.
  const bookingsLink = (id: number, name: string) => {
    const n = counts.get(id)?.length ?? 0
    if (!n) return <span className="faint">{t("periods.drill.count", { n })}</span>
    return <Link to="/transactions" className="btn small" search={contributingSearch(id, range.from, range.to)}>
      {t("periods.drill.count", { n })}<span className="sr-only"> {t("periods.drill.bookingsOf", { category: name })}</span></Link>
  }

  // The button keeps its place when the view flips, so keyboard focus stays on it.
  const toggle = <button type="button" className="btn small" onClick={() => setMode(mode === "chart" ? "table" : "chart")}>
    {mode === "chart" ? t("periods.table.showTable") : t("periods.table.showChart")}</button>

  return <>
    <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 8 }}>{toggle}</div>
    {mode === "chart"
      ? (empty && !spending.length ? <p className="faint">{empty}</p> : <EChart build={build} height={height} fill={fill} label={label}/>)
      : <div className="scroll-x">
        <table className="table">
          <caption className="sr-only">{label}</caption>
          <thead><tr><th scope="col">{t("periods.category")}</th><th scope="col" className="num">{t("periods.table.amount")}</th>
            <th scope="col" className="num">{t("periods.table.share", { period })}</th><th scope="col">{t("periods.table.bookings")}</th></tr></thead>
          <tbody>
            {table.rows.map(row => row.kind === "group"
              ? <tr key={row.key}><th scope="row" style={{ textAlign: "left" }}>{row.name}</th>
                <td className="num"><b>{row.amount}</b></td><td className="num"><b>{row.share}</b></td><td/></tr>
              : <tr key={row.key}>
                <th scope="row" style={{ textAlign: "left", fontWeight: 400, paddingLeft: 24 }}>
                  <span className="rank-name"><Dot color={row.color!}/><span>{row.name}</span></span></th>
                <td className="num">{row.amount}</td><td className="num">{row.share}</td>
                <td>{bookingsLink(row.id!, row.name)}</td>
              </tr>)}
            {!table.rows.length && <tr><td colSpan={4} className="faint">{t("periods.table.empty")}</td></tr>}
          </tbody>
          <tfoot><tr><th scope="row" style={{ textAlign: "left" }}>{t("periods.total")}</th>
            <td className="num"><b>{table.total}</b></td><td className="num"><b>{table.share}</b></td><td/></tr></tfoot>
        </table>
      </div>}
  </>
}
