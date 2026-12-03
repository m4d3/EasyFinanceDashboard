import { useState } from "react"
import { Link } from "@tanstack/react-router"
import { Card } from "@/components/ui"
import { useT } from "@/i18n"
import { formatDate, money } from "@/lib/format"
import type { Range } from "@/lib/period"
import { type Evidence, parseEuroInput, statementCheck } from "@/lib/statementCheck"
import type { Transaction } from "@/api/generated"

/** Read-only comparison of a statement with one account's bookings; the typed figures live only in this
 * component. `txs` are that single account's bookings. */
export function StatementCheck({ txs, range }: { txs: Transaction[]; range: Range }) {
  const t = useT()
  const [openingText, setOpeningText] = useState("")
  const [closingText, setClosingText] = useState("")
  const opening = parseEuroInput(openingText)
  const closing = parseEuroInput(closingText)
  const check = statementCheck(txs, range, { opening, closing })
  const invalid = (text: string, cents: number | null) => text.trim() !== "" && cents === null

  const source = (evidence: Evidence) => evidence.source === "bank"
    ? t("overview.statement.fromBank", { date: formatDate(evidence.date!) }) : t("overview.statement.fromStatement")
  const missing = (side: "opening" | "closing") => {
    const gap = check[side]
    if (typeof gap !== "string") return null
    if (side === "opening") return gap === "none" ? t("overview.statement.noneOpening") : t("overview.statement.ambiguousOpening")
    return gap === "none" ? t("overview.statement.noneClosing") : t("overview.statement.ambiguousClosing")
  }
  const needs = missing("opening") ?? missing("closing")

  return <Card title={t("overview.statement.title")} hint={t("overview.statement.hint")}>
    <div className="grid grid-2">
      <label className="field">{t("overview.statement.opening")}
        <input className="input" inputMode="decimal" value={openingText} placeholder={t("overview.statement.placeholder")}
          aria-invalid={invalid(openingText, opening)} onChange={event => setOpeningText(event.target.value)}/></label>
      <label className="field">{t("overview.statement.closing")}
        <input className="input" inputMode="decimal" value={closingText} placeholder={t("overview.statement.placeholder")}
          aria-invalid={invalid(closingText, closing)} onChange={event => setClosingText(event.target.value)}/></label>
    </div>
    {(invalid(openingText, opening) || invalid(closingText, closing)) && <p className="negative" role="alert">{t("overview.statement.invalid")}</p>}
    <table className="table" aria-live="polite">
      <tbody>
        <tr><td>{t("overview.statement.openingRow", { from: formatDate(check.window.from) })}
          {typeof check.opening === "object" && <div className="faint">{source(check.opening)}</div>}</td>
          <td className="num">{typeof check.opening === "object" ? money(check.opening.cents) : "–"}</td></tr>
        <tr><td>{t("overview.statement.movementsRow", { n: check.count, from: formatDate(check.window.from), to: formatDate(check.window.to) })}</td>
          <td className="num">{money(check.movements, { sign: true })}</td></tr>
        <tr><td>{t("overview.statement.computedRow")}</td><td className="num">{check.computed === null ? "–" : money(check.computed)}</td></tr>
        <tr><td>{t("overview.statement.closingRow")}
          {typeof check.closing === "object" && <div className="faint">{source(check.closing)}</div>}</td>
          <td className="num">{typeof check.closing === "object" ? money(check.closing.cents) : "–"}</td></tr>
      </tbody>
    </table>
    {needs && <p className="muted" role="status">{needs}</p>}
    {check.difference !== null && <p role="status" className={check.difference === 0 ? "positive" : "negative"}>
      {check.difference === 0 ? t("overview.statement.match")
        : t(check.difference > 0 ? "overview.statement.above" : "overview.statement.below", { amount: money(Math.abs(check.difference)) })}
    </p>}
    {check.foreign > 0 && <p className="faint">{t("overview.statement.foreign", { n: check.foreign })}</p>}
    <p className="faint">{t("overview.statement.caveat")}
      {" "}<Link to="/transactions" search={{ from: check.window.from, to: check.window.to }}>{t("overview.statement.showBookings")} →</Link></p>
  </Card>
}
