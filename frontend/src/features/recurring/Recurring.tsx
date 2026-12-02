import { useMemo, useState } from "react"
import { Link } from "@tanstack/react-router"
import { Check, EyeOff, ListFilter, RotateCcw, TrendingUp } from "lucide-react"
import type { RecurringSeries, RecurringStatusInput } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Dot, Empty, Kpi, PageHead, Segmented, Spark } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { call, sdk, useDataMutation } from "@/lib/api"
import type { Books } from "@/lib/books"
import { daysBetween, formatDate, money, plural } from "@/lib/format"
import { categoryOf, recurringSummary } from "@/lib/stats"

type Show = "active" | "ended" | "ignored" | "all"
// Payments expected within this many days of the newest booking count as "coming up".
const UPCOMING_DAYS = 35

export function Recurring() {
  return <WithBooks>{books => <RecurringPage books={books}/>}</WithBooks>
}

function RecurringPage({ books }: { books: Books }) {
  const { recurring, ledger, txs, latest } = books
  const { notify, fail } = useFeedback()
  const statusChange = useDataMutation((body: RecurringStatusInput) => call(sdk.setRecurringStatus({ body })))
  const [show, setShow] = useState<Show>("active")
  const [direction, setDirection] = useState<"out" | "in" | "all">("out")
  const amounts = useMemo(() => new Map(txs.map(tx => [tx.id, tx.amount_cents])), [txs])
  const summary = recurringSummary(recurring, ledger)

  const visible = recurring.filter(series => (direction === "all" || series.direction === direction) && (
    show === "all" || (show === "ignored" ? series.status === "ignored"
      : series.status !== "ignored" && (show === "active" ? series.active : !series.active))))
  const upcoming = recurring.filter(series => series.active && series.status !== "ignored"
    && daysBetween(latest, series.next_date) <= UPCOMING_DAYS).sort((a, b) => a.next_date.localeCompare(b.next_date))

  async function setStatus(series: RecurringSeries, status: RecurringSeries["status"]) {
    try {
      await statusChange.mutateAsync({ key: series.key, status })
      const undo = { label: "Undo", run: () => void setStatus({ ...series, status }, series.status) }
      if (status === "ignored") notify(`${series.name} is ignored and no longer counts as a fixed cost.`, undo)
      else if (status === "confirmed") notify(`${series.name} is confirmed as recurring.`, undo)
    } catch (error) {
      fail(error)
    }
  }

  return <>
    <PageHead title="Recurring payments" subtitle="Detected from regular gaps between bookings to the same payee or SEPA mandate"/>
    <div className="kpis">
      <Kpi label="Fixed costs / month" value={money(summary.fixedMonthly)} note={`${plural(summary.count, "active payment")}`}/>
      <Kpi label="Fixed costs / year" value={money(summary.fixedMonthly * 12)}/>
      <Kpi label="Regular income / month" value={money(summary.incomeMonthly)} note={plural(summary.incomeCount, "source")}/>
      <Kpi label="Left after fixed costs" value={money(summary.incomeMonthly - summary.fixedMonthly)}
        note={summary.incomeMonthly ? `${Math.round((summary.fixedMonthly / summary.incomeMonthly) * 100)} % of regular income is committed` : undefined}/>
    </div>

    <div className="stack" style={{ gap: 16 }}>
      <Card title="All recurring payments" actions={<div className="row">
        <Segmented label="Direction" value={direction} onChange={setDirection} options={[["out", "Payments"], ["in", "Income"], ["all", "Both"]] as const}/>
        <Segmented label="Status" value={show} onChange={setShow} options={[["active", "Active"], ["ended", "Ended"], ["ignored", "Ignored"], ["all", "All"]] as const}/>
      </div>}>
        <div style={{ margin: "0 -18px -18px" }}>
          <div className="series head"><span>Payee</span><span>Cadence</span><span className="num">Amount</span><span className="num hide-sm">Per year</span>
            <span className="hide-md">Next</span><span className="hide-md hide-sm">Trend</span><span/></div>
          {visible.map(series => {
            const category = categoryOf(series.category_id, ledger)
            const values = series.transaction_ids.map(id => Math.abs(amounts.get(id) ?? 0)).slice(-12)
            const until = daysBetween(latest, series.next_date)
            return <div key={series.key} className={`series ${series.status === "ignored" ? "ignored" : ""}`}>
              <span className="series-name">
                <strong>{series.name}{series.status === "confirmed" && <Check size={13} className="positive" aria-label="confirmed"/>}</strong>
                <small><Dot color={category.color}/> {category.name} · {series.purpose || `${series.count} payments`}</small>
              </span>
              <span><span className="badge accent">{series.cadence}</span></span>
              <span className={`num ${series.direction === "in" ? "positive" : ""}`} style={{ textAlign: "right" }}>
                {money(series.typical_amount_cents, { sign: true })}
                {series.price_change_pct ? <div><span className={`badge ${series.price_change_pct > 0 === (series.direction === "out") ? "warn" : "good"}`}>
                  <TrendingUp size={11}/>{series.price_change_pct > 0 ? "+" : ""}{series.price_change_pct}%</span></div>
                  : series.amount_varies && <div className="faint" style={{ fontSize: 12 }}>varies</div>}
              </span>
              <span className="num hide-sm" style={{ textAlign: "right" }}>{money(Math.abs(series.yearly_amount_cents))}</span>
              <span className="hide-md">{series.active ? <>{formatDate(series.next_date, "day")}
                <div className="faint" style={{ fontSize: 12 }}>{until >= 0 ? `in ${plural(until, "day")}` : `${plural(-until, "day")} overdue`}</div></>
                : <span className="faint">ended {formatDate(series.last_date, "month")}</span>}</span>
              <span className="hide-md hide-sm"><Spark values={values}/></span>
              <span className="row" style={{ justifyContent: "flex-end", gap: 2 }}>
                <Link to="/transactions" search={{ recurring: series.key }} className="btn small icon ghost" aria-label={`Show bookings of ${series.name}`} title="Show bookings"><ListFilter size={15}/></Link>
                {series.status === "ignored"
                  ? <button type="button" className="btn small icon ghost" title="Count again" aria-label={`Count ${series.name} again`} onClick={() => void setStatus(series, "auto")}><RotateCcw size={15}/></button>
                  : <>
                    {series.status !== "confirmed" && <button type="button" className="btn small icon ghost" title="Confirm" aria-label={`Confirm ${series.name}`} onClick={() => void setStatus(series, "confirmed")}><Check size={15}/></button>}
                    <button type="button" className="btn small icon ghost" title="Not recurring – ignore" aria-label={`Ignore ${series.name}`} onClick={() => void setStatus(series, "ignored")}><EyeOff size={15}/></button>
                  </>}
              </span>
            </div>
          })}
          {!visible.length && <Empty title="Nothing here">No recurring payments match these filters.</Empty>}
        </div>
      </Card>
      <Card title="Coming up" hint={`Expected in the ${UPCOMING_DAYS} days after ${formatDate(latest, "medium")}`}>
        <div className="rank-list upcoming">
          {upcoming.map(series => <div key={series.key} className="rank">
            <span className="rank-name"><span>{series.name}</span></span>
            <span className={`rank-value ${series.direction === "in" ? "positive" : ""}`}>{money(series.typical_amount_cents, { sign: true })}</span>
            <span className="rank-meta">{formatDate(series.next_date, "weekday")} · {series.cadence}</span>
          </div>)}
          {!upcoming.length && <p className="faint">No payments expected in this window.</p>}
        </div>
      </Card>
    </div>
  </>
}
