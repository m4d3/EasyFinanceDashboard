import { useMemo } from "react"
import { Link, useNavigate } from "@tanstack/react-router"
import { AlertTriangle, ArrowDownLeft, ArrowUpRight, CheckCircle2, Landmark, Lightbulb, PiggyBank, Receipt, Repeat } from "lucide-react"
import { balanceOption, cashFlowOption, flowOption } from "@/components/charts"
import { EChart } from "@/components/EChart"
import { PeriodPicker } from "@/components/PeriodPicker"
import { Card, Delta, Dot, Kpi, PageHead } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { type Books, usePersisted, useShownMonth } from "@/lib/books"
import { useT } from "@/i18n"
import { currencyNotice, money, percent } from "@/lib/format"
import { buildInsights } from "@/lib/insights"
import { type Period, describeRange, monthsBetween, previousRange, resolvePeriod } from "@/lib/period"
import { balanceSeries, foreignCurrencies, inRange, incomeByCategory, monthlyAverage, monthlyFlow, periodBalance, recurringSummary, spendingByCategory, topPayees, totals } from "@/lib/stats"
import { StatementCheck } from "./StatementCheck"

const insightIcons = { good: CheckCircle2, warn: AlertTriangle, info: Lightbulb }
const SHOWN_CATEGORIES = 9

export function Overview() {
  return <WithBooks>{books => <OverviewPage books={books}/>}</WithBooks>
}

function OverviewPage({ books }: { books: Books }) {
  const t = useT()
  const [period, setPeriod] = usePersisted<Period>("overview.period", { key: "12m" })
  const [, setMonth] = useShownMonth()
  const navigate = useNavigate()
  const { txs, ledger, recurring, earliest, latest, balanceAccounts } = books
  const range = useMemo(() => resolvePeriod(period, earliest, latest), [period, earliest, latest])
  // Every booking with a balance, independent of the period: changing the period only cuts it.
  const balanceTxs = useMemo(() => txs.filter(tx => balanceAccounts.has(tx.account_iban)), [txs, balanceAccounts])
  const allBalances = useMemo(() => balanceSeries(balanceTxs), [balanceTxs])

  const view = useMemo(() => {
    const current = inRange(txs, range)
    const months = monthsBetween(range.from, range.to)
    const flows = monthlyFlow(current, ledger, months)
    const spending = spendingByCategory(current, ledger)
    const previous = previousRange(range, period)
    return {
      current, months, flows, spending, foreign: foreignCurrencies(current),
      income: incomeByCategory(current, ledger),
      sums: totals(current, ledger),
      before: totals(inRange(txs, previous), ledger),
      balance: allBalances.filter(([day]) => day <= range.to),
      payees: topPayees(current, ledger),
      insights: buildInsights(txs, range, ledger, recurring, previous),
      fixed: recurringSummary(recurring, ledger),
    }
  }, [txs, ledger, recurring, range, period, allBalances])

  const { sums, before, flows, spending, income, balance } = view
  const notice = currencyNotice(view.foreign)
  const { closing: lastBalance, change: balanceChange } = periodBalance(allBalances, balanceTxs, range)
  const monthlySpending = monthlyAverage(flows)
  const cashFlow = useMemo(() => (colors: Parameters<typeof cashFlowOption>[1]) => cashFlowOption(flows, colors), [flows])
  const balanceChart = useMemo(() => (colors: Parameters<typeof balanceOption>[1]) =>
    balanceOption(balance.filter(([day]) => day >= range.from), colors), [balance, range.from])
  const flowChart = useMemo(() => (colors: Parameters<typeof flowOption>[2]) => flowOption(income, spending, colors), [income, spending])
  const top = spending.slice(0, SHOWN_CATEGORIES)
  const rest = spending.slice(SHOWN_CATEGORIES)
  const maxSpend = top[0]?.amount ?? 1

  return <>
    <PageHead title={t("overview.title")} subtitle={describeRange(range)}>
      <PeriodPicker value={period} onChange={setPeriod} earliest={earliest} latest={latest}/>
    </PageHead>

    {notice && <p className="faint" role="status">{notice}</p>}

    <div className="kpis six">
      <Kpi label={t("overview.income")} icon={<ArrowDownLeft size={14}/>} value={money(sums.income)}
        note={<><Delta now={sums.income} before={before.income} higherIsBetter/> {t("overview.vsPrevious")}</>}/>
      <Kpi label={t("overview.spending")} icon={<ArrowUpRight size={14}/>} value={money(sums.spending)}
        note={<><Delta now={sums.spending} before={before.spending} higherIsBetter={false}/> {t("overview.vsPrevious")}</>}/>
      <Kpi label={t("overview.saved")} icon={<PiggyBank size={14}/>} value={<span className={sums.net < 0 ? "negative" : ""}>{money(sums.net, { sign: true })}</span>}
        note={sums.savingsRate === null ? t("overview.noIncome") : t("overview.ofIncome", { rate: percent(sums.savingsRate) })}/>
      <Kpi label={t("overview.avgSpending")} icon={<Receipt size={14}/>} value={money(monthlySpending.average)}
        note={t("overview.overMonths", { n: monthlySpending.months })}/>
      <Kpi label={t("overview.balance")} icon={<Landmark size={14}/>} value={lastBalance == null ? "–" : money(lastBalance)}
        note={lastBalance === undefined ? t("overview.noBookings") : lastBalance === null ? t("overview.balanceUnknown")
          : balanceChange !== null ? t("overview.changeInPeriod", { change: money(balanceChange, { sign: true }) }) : undefined}/>
      {books.recurringReady
        ? <Kpi label={t("overview.fixedCosts")} icon={<Repeat size={14}/>} value={money(view.fixed.fixedMonthly)}
          note={<Link to="/recurring" className="muted">{t("overview.recurringCount", { n: view.fixed.count })} →</Link>}/>
        : <Kpi label={t("overview.fixedCosts")} icon={<Repeat size={14}/>} value="–"
          note={books.recurringError
            ? <button type="button" className="btn small" onClick={books.retryRecurring}>{t("overview.retry")}</button> : t("overview.loading")}/>}
    </div>

    <div className="grid grid-3">
      <Card className="span-2 fill" title={t("overview.cashFlow")} hint={t("overview.cashFlowHint")}
        actions={<div className="legend"><span><i style={{ background: "var(--series-income)" }}/>{t("overview.income")}</span>
          <span><i style={{ background: "var(--series-spending)" }}/>{t("overview.spending")}</span><span><i className="line" style={{ background: "var(--series-net)" }}/>{t("overview.net")}</span></div>}>
        <EChart build={cashFlow} height={340} fill label={t("overview.cashFlowLabel")}
          onClick={event => { setMonth(view.months[event.dataIndex]); void navigate({ to: "/monthly" }) }}/>
      </Card>
      <Card title={t("overview.insights")}>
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
      <Card title={t("overview.byCategory")} hint={t("overview.byCategoryHint")}>
        <div className="rank-list">
          {top.map(item => <Link key={item.id} className="rank" to="/transactions"
            search={{ categories: [item.id], from: range.from, to: range.to, direction: "out" }}>
            <span className="rank-name"><Dot color={item.color}/><span>{item.name}</span></span>
            <span className="rank-value">{money(item.amount)}</span>
            <span className="rank-bar"><i style={{ width: `${(item.amount / maxSpend) * 100}%`, background: item.color }}/></span>
            <span className="rank-meta">{percent(item.share)} · {t("overview.bookings", { n: item.count })}</span>
          </Link>)}
          {rest.length > 0 && <p className="faint">{t("overview.moreCategories", { n: rest.length, amount: money(rest.reduce((sum, item) => sum + item.amount, 0)) })}</p>}
        </div>
      </Card>
      <Card className="span-2 fill" title={t("overview.moneyFlow")} hint={t("overview.moneyFlowHint")}>
        {income.length || spending.length
          ? <EChart build={flowChart} height={Math.max(300, 26 * Math.max(income.length, new Set(spending.map(item => item.group)).size + 1))} fill label={t("overview.moneyFlowLabel")}/>
          : <p className="muted">{t("overview.noFlow")}</p>}
      </Card>
    </div>

    <div className="grid grid-3">
      <Card className="span-2" title={t("overview.balance")} hint={t("overview.balanceHint")}>
        <EChart build={balanceChart} height={240} label={t("overview.balanceLabel")}/>
      </Card>
      <Card title={t("overview.topPayees")}>
        <div className="rank-list">
          {view.payees.map(payee => <Link key={payee.name} className="rank" to="/transactions" search={{ q: payee.name, from: range.from, to: range.to }}>
            <span className="rank-name"><span>{payee.name}</span></span>
            <span className="rank-value">{money(payee.amount)}</span>
            <span className="rank-meta">{t("overview.payments", { n: payee.count })}</span>
          </Link>)}
        </div>
      </Card>
    </div>

    {books.scope
      ? <StatementCheck txs={txs} range={range}/>
      : <Card title={t("overview.statement.title")}><p className="muted">{t("overview.statement.pickAccount")}</p></Card>}
  </>
}
