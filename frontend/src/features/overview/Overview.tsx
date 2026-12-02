import { useMemo } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
import { AlertTriangle, ArrowDownLeft, ArrowUpRight, CheckCircle2, Landmark, Lightbulb, PiggyBank, Receipt, Repeat } from "lucide-react"
import { balanceOption, cashFlowOption, flowOption } from "@/components/charts"
import { EChart } from "@/components/EChart"
import { PeriodPicker } from "@/components/PeriodPicker"
import { Card, Delta, Dot, Kpi, PageHead } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { type Books, usePersisted, useShownMonth } from "@/lib/books"
import { currencyNotice, money, percent, plural } from "@/lib/format"
import { buildInsights } from "@/lib/insights"
import { type Period, describeRange, monthsBetween, previousRange, resolvePeriod } from "@/lib/period"
import { average, balanceSeries, foreignCurrencies, inRange, incomeByCategory, monthlyFlow, recurringSummary, spendingByCategory, topPayees, totals } from "@/lib/stats"

const insightIcons = { good: CheckCircle2, warn: AlertTriangle, info: Lightbulb }
const SHOWN_CATEGORIES = 9

export function Overview() {
  return <WithBooks>{books => <OverviewPage books={books}/>}</WithBooks>
}

function OverviewPage({ books }: { books: Books }) {
  const [period, setPeriod] = usePersisted<Period>("overview.period", { key: "12m" })
  const [, setMonth] = useShownMonth()
  const navigate = useNavigate()
  const { txs, ledger, recurring, earliest, latest, balanceAccounts } = books
  const range = useMemo(() => resolvePeriod(period, earliest, latest), [period, earliest, latest])
  // Every booking with a balance, independent of the period: changing the period only cuts it.
  const allBalances = useMemo(() => balanceSeries(txs.filter(tx => balanceAccounts.has(tx.account_iban))), [txs, balanceAccounts])

  const view = useMemo(() => {
    const current = inRange(txs, range)
    const months = monthsBetween(range.from, range.to)
    const flows = monthlyFlow(current, ledger, months)
    const spending = spendingByCategory(current, ledger)
    return {
      current, months, flows, spending, foreign: foreignCurrencies(current),
      income: incomeByCategory(current, ledger),
      sums: totals(current, ledger),
      before: totals(inRange(txs, previousRange(range)), ledger),
      balance: allBalances.filter(([day]) => day <= range.to),
      payees: topPayees(current, ledger),
      insights: buildInsights(txs, range, ledger, recurring),
      fixed: recurringSummary(recurring, ledger),
    }
  }, [txs, ledger, recurring, range, allBalances])

  const { sums, before, flows, spending, income, balance } = view
  const notice = currencyNotice(view.foreign)
  const lastBalance = balance.at(-1)?.[1]
  const startBalance = balance.find(([day]) => day >= range.from)?.[1]
  const fullMonths = flows.filter(flow => flow.spending > 0)
  const cashFlow = useMemo(() => (colors: Parameters<typeof cashFlowOption>[1]) => cashFlowOption(flows, colors), [flows])
  const balanceChart = useMemo(() => (colors: Parameters<typeof balanceOption>[1]) =>
    balanceOption(balance.filter(([day]) => day >= range.from), colors), [balance, range.from])
  const flowChart = useMemo(() => (colors: Parameters<typeof flowOption>[2]) => flowOption(income, spending, colors), [income, spending])
  const top = spending.slice(0, SHOWN_CATEGORIES)
  const rest = spending.slice(SHOWN_CATEGORIES)
  const maxSpend = top[0]?.amount ?? 1

  return <>
    <PageHead title="Overview" subtitle={describeRange(range)}>
      <PeriodPicker value={period} onChange={setPeriod} earliest={earliest} latest={latest}/>
    </PageHead>

    {notice && <p className="faint" role="status">{notice}</p>}

    <div className="kpis six">
      <Kpi label="Income" icon={<ArrowDownLeft size={14}/>} value={money(sums.income)}
        note={<><Delta now={sums.income} before={before.income} higherIsBetter/> vs previous period</>}/>
      <Kpi label="Spending" icon={<ArrowUpRight size={14}/>} value={money(sums.spending)}
        note={<><Delta now={sums.spending} before={before.spending} higherIsBetter={false}/> vs previous period</>}/>
      <Kpi label="Saved" icon={<PiggyBank size={14}/>} value={<span className={sums.net < 0 ? "negative" : ""}>{money(sums.net, { sign: true })}</span>}
        note={sums.savingsRate === null ? "No income in this period" : `${percent(sums.savingsRate)} of income`}/>
      <Kpi label="Avg. spending / month" icon={<Receipt size={14}/>} value={money(average(fullMonths.map(flow => flow.spending)))}
        note={`over ${plural(fullMonths.length, "month")}`}/>
      <Kpi label="Balance" icon={<Landmark size={14}/>} value={lastBalance === undefined ? "–" : money(lastBalance)}
        note={lastBalance === undefined ? "No bookings yet" : startBalance !== undefined ? `${money(lastBalance - startBalance, { sign: true })} in this period` : undefined}/>
      <Kpi label="Fixed costs / month" icon={<Repeat size={14}/>} value={money(view.fixed.fixedMonthly)}
        note={<Link to="/recurring" className="muted">{plural(view.fixed.count, "recurring payment")} →</Link>}/>
    </div>

    <div className="grid grid-3">
      <Card className="span-2 fill" title="Cash flow" hint="Income and spending per month; the line is what was left. Click a month for details."
        actions={<div className="legend"><span><i style={{ background: "var(--series-income)" }}/>Income</span>
          <span><i style={{ background: "var(--series-spending)" }}/>Spending</span><span><i className="line" style={{ background: "var(--series-net)" }}/>Net</span></div>}>
        <EChart build={cashFlow} height={340} fill label="Monthly income, spending and net"
          onClick={event => { setMonth(view.months[event.dataIndex]); void navigate({ to: "/monthly" }) }}/>
      </Card>
      <Card title="Insights">
        <div className="insights">
          {view.insights.map(insight => {
            const Icon = insightIcons[insight.tone]
            const body = <><span className={`insight-icon ${insight.tone}`}><Icon size={15}/></span>
              <span><strong>{insight.title}</strong><p>{insight.detail}</p></span></>
            return insight.search
              ? <Link key={insight.title} to="/transactions" search={insight.search} className="insight">{body}</Link>
              : <div key={insight.title} className="insight">{body}</div>
          })}
        </div>
      </Card>
    </div>

    <div className="grid grid-3">
      <Card title="Spending by category" hint="Click to see the bookings">
        <div className="rank-list">
          {top.map(item => <Link key={item.id} className="rank" to="/transactions"
            search={{ categories: [item.id], from: range.from, to: range.to, direction: "out" }}>
            <span className="rank-name"><Dot color={item.color}/><span>{item.name}</span></span>
            <span className="rank-value">{money(item.amount)}</span>
            <span className="rank-bar"><i style={{ width: `${(item.amount / maxSpend) * 100}%`, background: item.color }}/></span>
            <span className="rank-meta">{percent(item.share)} · {plural(item.count, "booking")}</span>
          </Link>)}
          {rest.length > 0 && <p className="faint">+ {plural(rest.length, "more category", "more categories")}: {money(rest.reduce((sum, item) => sum + item.amount, 0))}</p>}
        </div>
      </Card>
      <Card className="span-2 fill" title="Money flow" hint="Where income went, by category group">
        {income.length || spending.length
          ? <EChart build={flowChart} height={Math.max(300, 26 * Math.max(income.length, new Set(spending.map(item => item.group)).size + 1))} fill label="Flow from income to spending groups"/>
          : <p className="muted">No income or spending in this period.</p>}
      </Card>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title="Balance" hint="End-of-day account balance from the export">
        <EChart build={balanceChart} height={240} label="Account balance over time"/>
      </Card>
      <Card title="Top payees">
        <div className="rank-list">
          {view.payees.map(payee => <Link key={payee.name} className="rank" to="/transactions" search={{ q: payee.name, from: range.from, to: range.to }}>
            <span className="rank-name"><span>{payee.name}</span></span>
            <span className="rank-value">{money(payee.amount)}</span>
            <span className="rank-meta">{plural(payee.count, "payment")}</span>
          </Link>)}
        </div>
      </Card>
    </div>
  </>
}
