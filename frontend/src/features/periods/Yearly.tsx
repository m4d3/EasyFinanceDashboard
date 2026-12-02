import { useMemo } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { cashFlowOption, treemapOption } from "@/components/charts"
import { EChart, type Palette } from "@/components/EChart"
import { Card, Delta, Dot, HeatLegend, Kpi, PageHead, shade } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { type Books, usePersisted, useShownMonth } from "@/lib/books"
import { formatDate, money, percent, wholeMoney } from "@/lib/format"
import { monthEnd } from "@/lib/period"
import { average, categoryMonthMatrix, inRange, monthlyFlow, spendingByCategory, totals } from "@/lib/stats"

export function Yearly() {
  return <WithBooks>{books => <YearlyPage books={books}/>}</WithBooks>
}

function YearlyPage({ books }: { books: Books }) {
  const { txs, ledger } = books
  const years = useMemo(() => {
    const list: string[] = []
    for (let year = Number(books.earliest.slice(0, 4)); year <= Number(books.latest.slice(0, 4)); year++) list.push(String(year))
    return list
  }, [books.earliest, books.latest])
  const [stored, setYear] = usePersisted<string>("yearly.year", "")
  const [, setMonth] = useShownMonth()
  const navigate = useNavigate()
  const year = years.includes(stored) ? stored : years.at(-1)!
  const index = years.indexOf(year)
  const previousYear = String(Number(year) - 1)

  const view = useMemo(() => {
    const months = Array.from({ length: 12 }, (_, position) => `${year}-${String(position + 1).padStart(2, "0")}`)
    const current = inRange(txs, { from: `${year}-01-01`, to: `${year}-12-31` })
    const before = inRange(txs, { from: `${previousYear}-01-01`, to: `${previousYear}-12-31` })
    const flows = monthlyFlow(current, ledger, months)
    const previousFlows = monthlyFlow(before, ledger, months.map(month => `${previousYear}${month.slice(4)}`))
    const spending = spendingByCategory(current, ledger)
    const last = new Map(spendingByCategory(before, ledger).map(item => [item.id, item.amount]))
    return {
      months, flows, spending, last, hasPrevious: before.length > 0,
      previousSpending: previousFlows.map(flow => flow.spending),
      sums: totals(current, ledger), previous: totals(before, ledger),
      matrix: categoryMonthMatrix(current, ledger, months),
      activeMonths: flows.filter(flow => flow.income || flow.spending).length,
    }
  }, [txs, ledger, year, previousYear])

  const cashFlow = useMemo(() => (colors: Palette) => cashFlowOption(view.flows, colors,
    view.hasPrevious ? { name: `Spending ${previousYear}`, values: view.previousSpending } : undefined), [view, previousYear])
  const treemap = useMemo(() => (colors: Palette) => treemapOption(view.spending, colors), [view.spending])
  const cellMax = Math.max(1, ...view.matrix.flatMap(row => row.row))
  const monthly = view.flows.filter(flow => flow.spending > 0)

  return <>
    <PageHead title="Yearly overview" subtitle={view.hasPrevious ? `Compared with ${previousYear}` : "Twelve months at a glance"}>
      <div className="stepper">
        <button type="button" className="btn icon" aria-label="Previous year" disabled={index <= 0} onClick={() => setYear(years[index - 1])}><ChevronLeft size={16}/></button>
        <strong>{year}</strong>
        <button type="button" className="btn icon" aria-label="Next year" disabled={index >= years.length - 1} onClick={() => setYear(years[index + 1])}><ChevronRight size={16}/></button>
      </div>
    </PageHead>

    <div className="kpis">
      <Kpi label="Income" value={money(view.sums.income)} note={view.hasPrevious && <><Delta now={view.sums.income} before={view.previous.income} higherIsBetter/> vs {previousYear}</>}/>
      <Kpi label="Spending" value={money(view.sums.spending)} note={view.hasPrevious && <><Delta now={view.sums.spending} before={view.previous.spending} higherIsBetter={false}/> vs {previousYear}</>}/>
      <Kpi label="Saved" value={<span className={view.sums.net < 0 ? "negative" : ""}>{money(view.sums.net, { sign: true })}</span>}
        note={view.sums.savingsRate === null ? "No income" : `${percent(view.sums.savingsRate)} of income`}/>
      <Kpi label="Avg. spending / month" value={money(average(monthly.map(flow => flow.spending)))} note={`${view.activeMonths} months with bookings`}/>
    </div>

    <Card title="Month by month" hint={`Bars: income and spending · solid line: net${view.hasPrevious ? ` · dashed: spending in ${previousYear}` : ""} · click a month`}>
      <EChart build={cashFlow} height={300} label={`Income and spending per month in ${year}`}
        onClick={event => { setMonth(view.months[event.dataIndex]); void navigate({ to: "/monthly" }) }}/>
    </Card>

    <Card title="Spending per category and month" hint={<>Click a cell for its bookings. <HeatLegend/></>}>
      <div className="scroll-x">
        <table className="table heat">
          <thead><tr><th>Category</th>{view.months.map(month => <th key={month} className="num">{formatDate(`${month}-01`, "monthName")}</th>)}
            <th className="num">Total</th><th className="num">Ø / month</th></tr></thead>
          <tbody>
            {view.matrix.map(({ category, row, total }) => <tr key={category.id}>
              <td><span className="rank-name"><Dot color={category.color}/><span>{category.name}</span></span></td>
              {row.map((value, position) => {
                const level = shade(value, cellMax)
                return <td key={position} className={`cell ${level >= 4 ? "dark" : ""}`} style={{ background: `var(--seq-${level})` }}>
                  {value > 0 ? <Link to="/transactions" search={{ categories: [category.id], from: `${view.months[position]}-01`,
                    to: monthEnd(`${view.months[position]}-01`) }}>{wholeMoney(value)}</Link> : <span className="faint">–</span>}
                </td>
              })}
              <td className="num"><b>{wholeMoney(total)}</b></td>
              <td className="num muted">{wholeMoney(total / Math.max(1, view.activeMonths))}</td>
            </tr>)}
          </tbody>
        </table>
      </div>
    </Card>

    <div className="grid grid-2">
      <Card className="fill" title="Where the money went" hint="Area = share of the year's spending">
        <EChart build={treemap} height={360} fill label={`Spending by category group in ${year}`}/>
      </Card>
      <Card title={view.hasPrevious ? `Compared with ${previousYear}` : "Categories"}>
        <table className="table">
          <thead><tr><th>Category</th><th className="num">{year}</th>{view.hasPrevious && <><th className="num">{previousYear}</th><th className="num">Change</th></>}</tr></thead>
          <tbody>{view.spending.map(item => <tr key={item.id}>
            <td><span className="rank-name"><Dot color={item.color}/><span>{item.name}</span></span></td>
            <td className="num">{wholeMoney(item.amount)}</td>
            {view.hasPrevious && <><td className="num muted">{wholeMoney(view.last.get(item.id) ?? 0)}</td>
              <td className="num">{view.last.get(item.id) ? <Delta now={item.amount} before={view.last.get(item.id)!} higherIsBetter={false}/> : <span className="badge accent">new</span>}</td></>}
          </tr>)}</tbody>
        </table>
      </Card>
    </div>
  </>
}
