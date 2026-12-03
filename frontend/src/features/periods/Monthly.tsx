import { useMemo, useState } from "react"
import { Link } from "@tanstack/react-router"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { cumulativeOption } from "@/components/charts"
import { EChart, type Palette } from "@/components/EChart"
import { Card, Delta, Dot, HeatLegend, Kpi, PageHead, shade } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { useT } from "@/i18n"
import { type Books, useShownMonth } from "@/lib/books"
import { bookingMoney, cadenceLabel, formatDate, money, percent } from "@/lib/format"
import { locale } from "@/lib/language"
import { daysInMonth, monthEnd, monthOf, monthsBetween } from "@/lib/period"
import { average, categoryOf, cumulativeSpending, dailySpending, largestExpenses, payeeOf, pieceKey, spendingByCategory, totals } from "@/lib/stats"
import { SpendingChangeCard } from "./SpendingChange"
import { SpendingTreemap } from "./SpendingTreemap"
import { TargetsCard } from "./Targets"

// Six earlier months smooth out one-off purchases while still following recent habits.
const BASELINE_MONTHS = 6

// Monday first, like the calendar grid; the keys keep each weekday's short name in the catalog.
const WEEKDAYS = ["periods.monthly.weekday.mo", "periods.monthly.weekday.tu", "periods.monthly.weekday.we", "periods.monthly.weekday.th",
  "periods.monthly.weekday.fr", "periods.monthly.weekday.sa", "periods.monthly.weekday.su"] as const

export function Monthly() {
  return <WithBooks>{books => <MonthlyPage books={books}/>}</WithBooks>
}

function MonthlyPage({ books }: { books: Books }) {
  const t = useT()
  const { txs, ledger, recurring } = books
  const months = useMemo(() => monthsBetween(books.earliest, books.latest), [books.earliest, books.latest])
  const [stored, setMonth] = useShownMonth()
  const month = months.includes(stored) ? stored : months.at(-1)!
  const index = months.indexOf(month)
  const [day, setDay] = useState<string | null>(null)

  const view = useMemo(() => {
    const current = txs.filter(tx => monthOf(tx.booking_date) === month)
    const baselineMonths = months.slice(Math.max(0, index - BASELINE_MONTHS), index)
    const baselineSet = new Set(baselineMonths)
    const baseline = txs.filter(tx => baselineSet.has(monthOf(tx.booking_date)))
    const days = daysInMonth(month)
    const perMonth = baselineMonths.map(item => totals(txs.filter(tx => monthOf(tx.booking_date) === item), ledger))
    const spending = spendingByCategory(current, ledger)
    const usual = new Map(spendingByCategory(baseline, ledger).map(item => [item.id, item.amount / Math.max(1, baselineMonths.length)]))
    const ids = [...new Set([...spending.map(item => item.id), ...usual.keys()])]
    const comparison = ids.map(id => ({ category: categoryOf(id === -1 ? null : id, ledger), id,
      now: spending.find(item => item.id === id)?.amount ?? 0, usual: usual.get(id) ?? 0 }))
      .filter(row => row.now > 0 || row.usual >= 100).sort((a, b) => Math.max(b.now, b.usual) - Math.max(a.now, a.usual))
    const averageLine = new Array<number>(days).fill(0)
    for (const item of baselineMonths) {
      cumulativeSpending(baseline, ledger, item, days).forEach((value, position) => { averageLine[position] += value / baselineMonths.length })
    }
    return {
      current, sums: totals(current, ledger), spending, usual, baselineMonths: baselineMonths.length, comparison,
      daily: dailySpending(current, ledger), days,
      baseline: { income: average(perMonth.map(item => item.income)), spending: average(perMonth.map(item => item.spending)) },
      lines: { now: cumulativeSpending(current, ledger, month, days), previous: index > 0 ? cumulativeSpending(txs, ledger, months[index - 1], days) : null,
        average: baselineMonths.length ? averageLine.map(Math.round) : null },
      largest: largestExpenses(current, ledger, 8),
    }
  }, [txs, ledger, month, months, index])

  const chart = useMemo(() => (colors: Palette) => cumulativeOption(view.days, [
    { name: formatDate(`${month}-01`, "monthLong"), values: trimFuture(view.lines.now, month, books.latest), color: colors.spending },
    ...(view.lines.previous ? [{ name: formatDate(`${months[index - 1]}-01`, "monthLong"), values: view.lines.previous, color: colors.secondary }] : []),
    ...(view.lines.average ? [{ name: t("periods.monthly.average", { n: BASELINE_MONTHS }), values: view.lines.average, color: colors.faint, dashed: true }] : []),
  ], colors), [view, month, months, index, books.latest, t])

  const live = recurring.filter(series => series.active && series.status !== "ignored" && series.direction === "out")
  const paidIds = new Set(view.current.map(tx => tx.id))
  const due = live.map(series => ({ series, paid: series.transaction_ids.some(id => paidIds.has(id)) }))
    .filter(({ series, paid }) => paid || monthOf(series.next_date) === month)
  const maxComparison = Math.max(1, ...view.comparison.map(row => Math.max(row.now, row.usual)))
  const maxDay = Math.max(0, ...view.daily.values())
  const leading = (new Date(`${month}-01T00:00:00Z`).getUTCDay() + 6) % 7
  const dayRows = day ? view.current.filter(tx => tx.booking_date === day) : []

  return <>
    <PageHead title={t("periods.monthly.title")} subtitle={t("periods.monthly.subtitle", { n: BASELINE_MONTHS })}>
      <div className="stepper">
        <button type="button" className="btn icon" aria-label={t("periods.monthly.previous")} disabled={index <= 0} onClick={() => { setMonth(months[index - 1]); setDay(null) }}><ChevronLeft size={16}/></button>
        <select className="select" aria-label={t("periods.monthly.month")} value={month} onChange={event => { setMonth(event.target.value); setDay(null) }}>
          {[...months].reverse().map(item => <option key={item} value={item}>{formatDate(`${item}-01`, "monthLong")}</option>)}
        </select>
        <button type="button" className="btn icon" aria-label={t("periods.monthly.next")} disabled={index >= months.length - 1} onClick={() => { setMonth(months[index + 1]); setDay(null) }}><ChevronRight size={16}/></button>
      </div>
    </PageHead>

    <div className="kpis">
      <Kpi label={t("periods.income")} value={money(view.sums.income)} note={<><Delta now={view.sums.income} before={view.baseline.income} higherIsBetter/> {t("periods.monthly.vsAverage")}</>}/>
      <Kpi label={t("periods.spending")} value={money(view.sums.spending)} note={<><Delta now={view.sums.spending} before={view.baseline.spending} higherIsBetter={false}/> {t("periods.monthly.vsAverageOf", { amount: money(view.baseline.spending) })}</>}/>
      <Kpi label={t("periods.saved")} value={<span className={view.sums.net < 0 ? "negative" : ""}>{money(view.sums.net, { sign: true })}</span>}
        note={view.sums.savingsRate === null ? t("periods.monthly.noIncome") : t("periods.ofIncome", { percent: percent(view.sums.savingsRate) })}/>
      <Kpi label={t("periods.monthly.bookings")} value={view.current.length} note={<Link to="/transactions" className="muted"
        search={{ from: `${month}-01`, to: monthEnd(`${month}-01`) }}>{t("periods.monthly.showAll")}</Link>}/>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title={t("periods.monthly.cumulativeTitle")} hint={t("periods.monthly.cumulativeHint")}>
        <EChart build={chart} height={280} label={t("periods.monthly.cumulativeLabel")}/>
      </Card>
      <Card title={t("periods.monthly.dailyTitle")} hint={<>{t("periods.monthly.dailyHint")} <HeatLegend/></>}>
        <div className="calendar">
          {WEEKDAYS.map(key => <span key={key} className="weekday">{t(key)}</span>)}
          {Array.from({ length: leading }, (_, position) => <span key={`blank-${position}`} className="day blank"/>)}
          {Array.from({ length: view.days }, (_, position) => {
            const date = `${month}-${String(position + 1).padStart(2, "0")}`
            const spent = view.daily.get(date) ?? 0
            const level = shade(spent, maxDay)
            return <button key={date} type="button" className={`day ${level >= 4 ? "dark" : ""}`} aria-pressed={day === date}
              style={{ background: `var(--seq-${level})` }} title={`${formatDate(date, "weekday")}: ${money(spent)}`}
              onClick={() => setDay(day === date ? null : date)}>
              <span>{position + 1}</span>{spent > 0 && <b>{Math.round(spent / 100).toLocaleString(locale())}</b>}
            </button>
          })}
        </div>
        {day && <div className="rank-list" style={{ marginTop: 12 }}>
          <strong>{formatDate(day, "weekday")}</strong>
          {dayRows.length ? dayRows.map(tx => <div key={tx.id} className="rank"><span className="rank-name"><span>{payeeOf(tx)}</span></span>
            <span className={`rank-value ${tx.amount_cents > 0 ? "positive" : ""}`}>{bookingMoney(tx)}</span></div>)
            : <p className="faint">{t("periods.monthly.noBookingsDay")}</p>}
        </div>}
      </Card>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title={t("periods.monthly.againstAverage")} hint={t("periods.monthly.againstAverageHint")}>
        <div className="rank-list">
          {view.comparison.map(row => <Link key={row.id} to="/transactions" className="rank"
            search={{ categories: [row.id], from: `${month}-01`, to: monthEnd(`${month}-01`) }}>
            <span className="rank-name"><Dot color={row.category.color}/><span>{row.category.name}</span></span>
            <span className="rank-value">{money(row.now)} <Delta now={row.now} before={row.usual} higherIsBetter={false}/></span>
            <span className="rank-bar" style={{ position: "relative" }}>
              <i style={{ width: `${(row.now / maxComparison) * 100}%`, background: row.category.color }}/>
              <b style={{ position: "absolute", top: -3, bottom: -3, width: 2, left: `${(row.usual / maxComparison) * 100}%`, background: "var(--foreground)" }} aria-hidden/>
            </span>
            <span className="rank-meta">{t("periods.monthly.averageAmount", { amount: money(row.usual) })}</span>
          </Link>)}
        </div>
      </Card>
      <div className="stack">
        <Card title={t("periods.monthly.largest")}>
          <div className="rank-list">
            {view.largest.map(tx => <Link key={pieceKey(tx)} to="/transactions" className="rank" search={{ q: payeeOf(tx), from: tx.booking_date, to: tx.booking_date }}>
              <span className="rank-name"><span>{payeeOf(tx)}</span></span><span className="rank-value">{money(-tx.amount_cents)}</span>
              <span className="rank-meta">{formatDate(tx.booking_date, "day")} · {categoryOf(tx.category_id, ledger).name}</span></Link>)}
          </div>
        </Card>
        <Card title={t("periods.monthly.fixedCosts")}
          hint={t("periods.monthly.fixedCostsHint", { paid: due.filter(item => item.paid).length, open: due.filter(item => !item.paid).length })}>
          <div className="rank-list">
            {due.map(({ series, paid }) => <div key={series.key} className="rank">
              <span className="rank-name"><span>{series.name}</span></span>
              <span className="rank-value">{money(-series.typical_amount_cents, { currency: series.currency })}</span>
              <span className="rank-meta">{paid ? t("periods.monthly.paid") : t("periods.monthly.expected", { date: formatDate(series.next_date, "day") })} ·{cadenceLabel(series.cadence)}</span>
            </div>)}
            {!books.recurringReady && (books.recurringError
              ? <p className="faint">{t("periods.monthly.recurringFailed")} <button type="button" className="btn small" onClick={books.retryRecurring}>{t("periods.monthly.retry")}</button></p>
              : <p className="faint">{t("periods.monthly.recurringLoading")}</p>)}
            {books.recurringReady && !due.length && <p className="faint">{t("periods.monthly.noRecurring")}</p>}
          </div>
        </Card>
      </div>
    </div>

    <div className="grid grid-2">
      <SpendingChangeCard key={month} books={books} month={month} previous={index > 0 ? months[index - 1] : null}/>
      <TargetsCard key={`targets-${month}`} books={books} month={month} spending={view.spending} usual={view.usual}
        baselineMonths={view.baselineMonths}/>
    </div>

    <Card title={t("periods.whereMoneyWent")} hint={t("periods.monthly.shareHint")}>
      <SpendingTreemap spending={view.spending} bookings={view.current} books={books} period={formatDate(`${month}-01`, "monthLong")}
        range={{ from: `${month}-01`, to: monthEnd(`${month}-01`) }} label={t("periods.groupSpending", { period: formatDate(`${month}-01`, "monthLong") })} empty={t("periods.monthly.noSpending")} height={360}/>
    </Card>
  </>
}

/** Stop the current month's line at the newest booking instead of drawing a flat future. */
function trimFuture(values: number[], month: string, latest: string) {
  if (monthOf(latest) !== month) return values
  const last = Number(latest.slice(8))
  return values.map((value, position) => (position < last ? value : null))
}

