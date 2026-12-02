import { useMemo, useState } from "react"
import { Link } from "@tanstack/react-router"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { cumulativeOption, treemapOption } from "@/components/charts"
import { EChart, type Palette } from "@/components/EChart"
import { Card, Delta, Dot, HeatLegend, Kpi, PageHead, shade } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { type Books, useShownMonth } from "@/lib/books"
import { formatDate, money, percent, plural } from "@/lib/format"
import { daysInMonth, monthEnd, monthOf, monthsBetween } from "@/lib/period"
import { average, categoryOf, counted, cumulativeSpending, dailySpending, payeeOf, spendingByCategory, totals } from "@/lib/stats"

// Six earlier months smooth out one-off purchases while still following recent habits.
const BASELINE_MONTHS = 6

export function Monthly() {
  return <WithBooks>{books => <MonthlyPage books={books}/>}</WithBooks>
}

function MonthlyPage({ books }: { books: Books }) {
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
      current, sums: totals(current, ledger), spending, comparison, daily: dailySpending(current, ledger), days,
      baseline: { income: average(perMonth.map(item => item.income)), spending: average(perMonth.map(item => item.spending)) },
      lines: { now: cumulativeSpending(current, ledger, month, days), previous: index > 0 ? cumulativeSpending(txs, ledger, months[index - 1], days) : null,
        average: baselineMonths.length ? averageLine.map(Math.round) : null },
      largest: current.filter(tx => tx.amount_cents < 0 && counted(tx, ledger)).sort((a, b) => a.amount_cents - b.amount_cents).slice(0, 8),
    }
  }, [txs, ledger, month, months, index])

  const chart = useMemo(() => (colors: Palette) => cumulativeOption(view.days, [
    { name: formatDate(`${month}-01`, "monthLong"), values: trimFuture(view.lines.now, month, books.latest), color: colors.spending },
    ...(view.lines.previous ? [{ name: formatDate(`${months[index - 1]}-01`, "monthLong"), values: view.lines.previous, color: colors.secondary }] : []),
    ...(view.lines.average ? [{ name: `${BASELINE_MONTHS}-month average`, values: view.lines.average, color: colors.faint, dashed: true }] : []),
  ], colors), [view, month, months, index, books.latest])

  const live = recurring.filter(series => series.active && series.status !== "ignored" && series.direction === "out")
  const paidIds = new Set(view.current.map(tx => tx.id))
  const due = live.map(series => ({ series, paid: series.transaction_ids.some(id => paidIds.has(id)) }))
    .filter(({ series, paid }) => paid || monthOf(series.next_date) === month)
  const treemap = useMemo(() => (colors: Palette) => treemapOption(view.spending, colors), [view.spending])
  const maxComparison = Math.max(1, ...view.comparison.map(row => Math.max(row.now, row.usual)))
  const maxDay = Math.max(0, ...view.daily.values())
  const leading = (new Date(`${month}-01T00:00:00Z`).getUTCDay() + 6) % 7
  const dayRows = day ? view.current.filter(tx => tx.booking_date === day) : []

  return <>
    <PageHead title="Monthly overview" subtitle={`Compared with the ${BASELINE_MONTHS} months before`}>
      <div className="stepper">
        <button type="button" className="btn icon" aria-label="Previous month" disabled={index <= 0} onClick={() => { setMonth(months[index - 1]); setDay(null) }}><ChevronLeft size={16}/></button>
        <select className="select" aria-label="Month" value={month} onChange={event => { setMonth(event.target.value); setDay(null) }}>
          {[...months].reverse().map(item => <option key={item} value={item}>{formatDate(`${item}-01`, "monthLong")}</option>)}
        </select>
        <button type="button" className="btn icon" aria-label="Next month" disabled={index >= months.length - 1} onClick={() => { setMonth(months[index + 1]); setDay(null) }}><ChevronRight size={16}/></button>
      </div>
    </PageHead>

    <div className="kpis">
      <Kpi label="Income" value={money(view.sums.income)} note={<><Delta now={view.sums.income} before={view.baseline.income} higherIsBetter/> vs average</>}/>
      <Kpi label="Spending" value={money(view.sums.spending)} note={<><Delta now={view.sums.spending} before={view.baseline.spending} higherIsBetter={false}/> vs average of {money(view.baseline.spending)}</>}/>
      <Kpi label="Saved" value={<span className={view.sums.net < 0 ? "negative" : ""}>{money(view.sums.net, { sign: true })}</span>}
        note={view.sums.savingsRate === null ? "No income this month" : `${percent(view.sums.savingsRate)} of income`}/>
      <Kpi label="Bookings" value={view.current.length} note={<Link to="/transactions" className="muted"
        search={{ from: `${month}-01`, to: monthEnd(`${month}-01`) }}>Show all →</Link>}/>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title="Spending through the month" hint="Running total by day of month">
        <EChart build={chart} height={280} label="Cumulative spending by day compared with the previous month and the average"/>
      </Card>
      <Card title="Daily spending" hint={<>Whole euros. Click a day. <HeatLegend/></>}>
        <div className="calendar">
          {["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map(name => <span key={name} className="weekday">{name}</span>)}
          {Array.from({ length: leading }, (_, position) => <span key={`blank-${position}`} className="day blank"/>)}
          {Array.from({ length: view.days }, (_, position) => {
            const date = `${month}-${String(position + 1).padStart(2, "0")}`
            const spent = view.daily.get(date) ?? 0
            const level = shade(spent, maxDay)
            return <button key={date} type="button" className={`day ${level >= 4 ? "dark" : ""}`} aria-pressed={day === date}
              style={{ background: `var(--seq-${level})` }} title={`${formatDate(date, "weekday")}: ${money(spent)}`}
              onClick={() => setDay(day === date ? null : date)}>
              <span>{position + 1}</span>{spent > 0 && <b>{Math.round(spent / 100).toLocaleString()}</b>}
            </button>
          })}
        </div>
        {day && <div className="rank-list" style={{ marginTop: 12 }}>
          <strong>{formatDate(day, "weekday")}</strong>
          {dayRows.length ? dayRows.map(tx => <div key={tx.id} className="rank"><span className="rank-name"><span>{payeeOf(tx)}</span></span>
            <span className={`rank-value ${tx.amount_cents > 0 ? "positive" : ""}`}>{money(tx.amount_cents, { sign: true })}</span></div>)
            : <p className="faint">No bookings on this day.</p>}
        </div>}
      </Card>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title="Categories against your average" hint="Bar = this month, line = monthly average">
        <div className="rank-list">
          {view.comparison.map(row => <Link key={row.id} to="/transactions" className="rank"
            search={{ categories: [row.id], from: `${month}-01`, to: monthEnd(`${month}-01`) }}>
            <span className="rank-name"><Dot color={row.category.color}/><span>{row.category.name}</span></span>
            <span className="rank-value">{money(row.now)} <Delta now={row.now} before={row.usual} higherIsBetter={false}/></span>
            <span className="rank-bar" style={{ position: "relative" }}>
              <i style={{ width: `${(row.now / maxComparison) * 100}%`, background: row.category.color }}/>
              <b style={{ position: "absolute", top: -3, bottom: -3, width: 2, left: `${(row.usual / maxComparison) * 100}%`, background: "var(--foreground)" }} aria-hidden/>
            </span>
            <span className="rank-meta">Average {money(row.usual)}</span>
          </Link>)}
        </div>
      </Card>
      <div className="stack">
        <Card title="Largest payments">
          <div className="rank-list">
            {view.largest.map(tx => <Link key={tx.id} to="/transactions" className="rank" search={{ q: payeeOf(tx), from: tx.booking_date, to: tx.booking_date }}>
              <span className="rank-name"><span>{payeeOf(tx)}</span></span><span className="rank-value">{money(-tx.amount_cents)}</span>
              <span className="rank-meta">{formatDate(tx.booking_date, "day")} · {categoryOf(tx.category_id, ledger).name}</span></Link>)}
          </div>
        </Card>
        <Card title="Fixed costs this month" hint={`${due.filter(item => item.paid).length} paid, ${due.filter(item => !item.paid).length} still expected`}>
          <div className="rank-list">
            {due.map(({ series, paid }) => <div key={series.key} className="rank">
              <span className="rank-name"><span>{series.name}</span></span>
              <span className="rank-value">{money(-series.typical_amount_cents)}</span>
              <span className="rank-meta">{paid ? "Paid" : `Expected around ${formatDate(series.next_date, "day")}`} · {series.cadence}</span>
            </div>)}
            {!due.length && <p className="faint">No recurring payments in this month.</p>}
          </div>
        </Card>
      </div>
    </div>

    <Card title="Where the money went" hint="Area = share of the month's spending">
      {view.spending.length
        ? <EChart build={treemap} height={360} label={`Spending by category group in ${formatDate(`${month}-01`, "monthLong")}`}/>
        : <p className="faint">No spending in this month.</p>}
    </Card>
  </>
}

/** Stop the current month's line at the newest booking instead of drawing a flat future. */
function trimFuture(values: number[], month: string, latest: string) {
  if (monthOf(latest) !== month) return values
  const last = Number(latest.slice(8))
  return values.map((value, position) => (position < last ? value : null))
}

