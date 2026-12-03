import { useMemo, useState } from "react"
import { Link } from "@tanstack/react-router"
import { ForecastCard } from "./ForecastCard"
import { Check, EyeOff, ListFilter, RotateCcw, TrendingUp } from "lucide-react"
import type { RecurringSeries, RecurringStatusInput } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Dot, Empty, Failure, Kpi, Loading, PageHead, Segmented, Spark } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { call, sdk, useDataMutation } from "@/lib/api"
import type { Books } from "@/lib/books"
import { useT } from "@/i18n"
import { accountForecast } from "@/lib/forecast"
import { cadenceLabel, daysBetween, formatDate, money } from "@/lib/format"
import { UPCOMING_DAYS, categoryOf, recurringSummary, upcomingPayments } from "@/lib/stats"

type Show = "active" | "ended" | "ignored" | "all"

export function Recurring() {
  return <WithBooks>{books => books.recurringReady ? <RecurringPage books={books}/> : <RecurringUnavailable books={books}/>}</WithBooks>
}

/** Neither zero fixed costs nor an empty list while the series are loading or their request failed. */
function RecurringUnavailable({ books }: { books: Books }) {
  const t = useT()
  return <>
    <PageHead title={t("recurring.title")} subtitle={t("recurring.subtitle")}/>
    {books.recurringError ? <Failure error={books.recurringError} retry={books.retryRecurring}/> : <Loading what={t("recurring.loading")}/>}
  </>
}

function RecurringPage({ books }: { books: Books }) {
  const { recurring, ledger, txs, latest, scope } = books
  const t = useT()
  const { notify, fail } = useFeedback()
  const statusChange = useDataMutation((body: RecurringStatusInput) => call(sdk.setRecurringStatus({ body })))
  const [show, setShow] = useState<Show>("active")
  const [direction, setDirection] = useState<"out" | "in" | "all">("out")
  const amounts = useMemo(() => new Map(txs.map(tx => [tx.id, tx.amount_cents])), [txs])
  const summary = recurringSummary(recurring, ledger)
  const foreign = recurring.filter(series => series.active && series.status !== "ignored" && series.currency !== "EUR")

  const visible = recurring.filter(series => (direction === "all" || series.direction === direction) && (
    show === "all" || (show === "ignored" ? series.status === "ignored"
      : series.status !== "ignored" && (show === "active" ? series.active : !series.active))))
  const upcoming = upcomingPayments(recurring, latest)
  const forecast = useMemo(() => scope ? accountForecast(scope, txs, recurring) : null, [scope, txs, recurring])

  async function setStatus(series: RecurringSeries, status: RecurringSeries["status"]) {
    try {
      await statusChange.mutateAsync({ key: series.key, status, account: scope })
      const undo = { label: t("recurring.undo"), run: () => void setStatus({ ...series, status }, series.status) }
      if (status === "ignored") notify(t("recurring.ignored", { name: series.name }), undo)
      else if (status === "confirmed") notify(t("recurring.confirmedNotice", { name: series.name }), undo)
    } catch (error) {
      fail(error)
    }
  }

  return <>
    <PageHead title={t("recurring.title")} subtitle={t("recurring.subtitle")}/>
    <div className="kpis">
      <Kpi label={t("recurring.fixedMonthly")} value={money(summary.fixedMonthly)} note={t("recurring.activePayments", { n: summary.count })}/>
      <Kpi label={t("recurring.fixedYearly")} value={money(summary.fixedMonthly * 12)}/>
      <Kpi label={t("recurring.incomeMonthly")} value={money(summary.incomeMonthly)} note={t("recurring.sources", { n: summary.incomeCount })}/>
      <Kpi label={t("recurring.left")} value={money(summary.incomeMonthly - summary.fixedMonthly)}
        note={summary.incomeMonthly ? t("recurring.committed", { pct: Math.round((summary.fixedMonthly / summary.incomeMonthly) * 100) }) : undefined}/>
    </div>
    {foreign.length > 0 && <p className="faint" role="status">
      {t("recurring.foreign", { n: foreign.length, currencies: [...new Set(foreign.map(series => series.currency))].sort().join(", ") })}</p>}

    <div className="stack" style={{ gap: 16 }}>
      <Card title={t("recurring.all")} actions={<div className="row">
        <Segmented label={t("recurring.direction")} value={direction} onChange={setDirection} options={[["out", t("recurring.out")], ["in", t("recurring.in")], ["all", t("recurring.both")]] as const}/>
        <Segmented label={t("recurring.status")} value={show} onChange={setShow} options={[["active", t("recurring.active")], ["ended", t("recurring.ended")], ["ignored", t("recurring.ignoredStatus")], ["all", t("recurring.allStatuses")]] as const}/>
      </div>}>
        <div style={{ margin: "0 -18px -18px" }}>
          <div className="series head"><span>{t("recurring.col.payee")}</span><span>{t("recurring.col.cadence")}</span><span className="num">{t("recurring.col.amount")}</span><span className="num hide-sm">{t("recurring.col.yearly")}</span>
            <span className="hide-md">{t("recurring.col.next")}</span><span className="hide-md hide-sm">{t("recurring.col.trend")}</span><span/></div>
          {visible.map(series => {
            const category = categoryOf(series.category_id, ledger)
            const values = series.transaction_ids.map(id => Math.abs(amounts.get(id) ?? 0)).slice(-12)
            const until = daysBetween(latest, series.next_date)
            return <div key={series.key} className={`series ${series.status === "ignored" ? "ignored" : ""}`}>
              <span className="series-name">
                <strong>{series.name}{series.status === "confirmed" && <Check size={13} className="positive" aria-label={t("recurring.confirmedMark")}/>}</strong>
                <small><Dot color={category.color}/> {category.name} · {series.purpose || t("recurring.paymentCount", { n: series.count })}</small>
              </span>
              <span><span className="badge accent">{cadenceLabel(series.cadence)}</span></span>
              <span className={`num ${series.direction === "in" ? "positive" : ""}`} style={{ textAlign: "right" }}>
                {money(series.typical_amount_cents, { sign: true, currency: series.currency })}
                {series.price_change_pct ? <div><span className={`badge ${series.price_change_pct > 0 === (series.direction === "out") ? "warn" : "good"}`}>
                  <TrendingUp size={11}/>{series.price_change_pct > 0 ? "+" : ""}{series.price_change_pct}%</span></div>
                  : series.amount_varies && <div className="faint" style={{ fontSize: 12 }}>{t("recurring.varies")}</div>}
              </span>
              <span className="num hide-sm" style={{ textAlign: "right" }}>{money(Math.abs(series.yearly_amount_cents), { currency: series.currency })}</span>
              <span className="hide-md">{series.active ? <>{formatDate(series.next_date, "day")}
                <div className="faint" style={{ fontSize: 12 }}>{until >= 0 ? t("recurring.dueIn", { n: until }) : t("recurring.overdue", { n: -until })}</div></>
                : <span className="faint">{t("recurring.endedOn", { date: formatDate(series.last_date, "month") })}</span>}</span>
              <span className="hide-md hide-sm"><Spark values={values}/></span>
              <span className="row" style={{ justifyContent: "flex-end", gap: 2 }}>
                <Link to="/transactions" search={{ recurring: series.key }} className="btn small icon ghost" aria-label={t("recurring.showBookingsOf", { name: series.name })} title={t("recurring.showBookings")}><ListFilter size={15}/></Link>
                {series.status === "ignored"
                  ? <button type="button" className="btn small icon ghost" title={t("recurring.countAgain")} aria-label={t("recurring.countAgainOf", { name: series.name })} onClick={() => void setStatus(series, "auto")}><RotateCcw size={15}/></button>
                  : <>
                    {series.status !== "confirmed" && <button type="button" className="btn small icon ghost" title={t("recurring.confirm")} aria-label={t("recurring.confirmOf", { name: series.name })} onClick={() => void setStatus(series, "confirmed")}><Check size={15}/></button>}
                    <button type="button" className="btn small icon ghost" title={t("recurring.ignoreTitle")} aria-label={t("recurring.ignoreOf", { name: series.name })} onClick={() => void setStatus(series, "ignored")}><EyeOff size={15}/></button>
                  </>}
              </span>
            </div>
          })}
          {!visible.length && <Empty title={t("recurring.emptyTitle")}>{t("recurring.empty")}</Empty>}
        </div>
      </Card>
      <Card title={t("recurring.upcoming")} hint={t("recurring.upcomingHint", { days: UPCOMING_DAYS, date: formatDate(latest, "medium") })}>
        <div className="rank-list upcoming">
          {upcoming.map(series => <div key={series.key} className="rank">
            <span className="rank-name"><span>{series.name}</span></span>
            <span className={`rank-value ${series.direction === "in" ? "positive" : ""}`}>{money(series.typical_amount_cents, { sign: true, currency: series.currency })}</span>
            <span className="rank-meta">{formatDate(series.next_date, "weekday")} · {cadenceLabel(series.cadence)}</span>
          </div>)}
          {!upcoming.length && <p className="faint">{t("recurring.upcomingEmpty")}</p>}
        </div>
      </Card>
      <ForecastCard forecast={forecast}/>
    </div>
  </>
}
