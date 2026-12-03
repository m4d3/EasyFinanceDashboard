import { Link } from "@tanstack/react-router"
import { CalendarDays, CalendarRange, FileUp, LayoutDashboard, ListFilter, Repeat, Settings, ShieldCheck, Tags, Wallet } from "lucide-react"
import { useT } from "@/i18n"
import { useAccounts, useTransactions } from "@/lib/api"
import { usePersisted } from "@/lib/books"
import { KIND_NAMES } from "@/lib/format"
import { isUncategorised } from "@/lib/split"

const analysis = [
  ["/", "nav.overview", LayoutDashboard], ["/transactions", "nav.transactions", ListFilter], ["/monthly", "nav.monthly", CalendarDays],
  ["/yearly", "nav.yearly", CalendarRange], ["/recurring", "nav.recurring", Repeat],
] as const
const manage = [["/organize", "nav.organize", Tags], ["/import", "nav.import", FileUp], ["/settings", "nav.settings", Settings]] as const

export function Sidebar() {
  const t = useT()
  const { data } = useTransactions()
  const [account, setAccount] = usePersisted<string>("account", "all")
  const { data: accounts = [] } = useAccounts()
  const open = (data ?? []).filter(isUncategorised).length

  return <nav className="sidebar" aria-label={t("nav.label")}>
    <div className="brand"><span className="brand-mark"><Wallet size={17}/></span><span className="brand-name">{t("app.name")}</span></div>
    {analysis.map(([to, label, Icon]) => <Link key={to} to={to} className="nav-link" activeOptions={{ exact: to === "/" }}>
      <Icon size={17}/>{t(label)}
      {to === "/transactions" && open > 0 && <span className="badge warn" title={t("nav.uncategorised", { n: open })}>{open}</span>}
    </Link>)}
    <div className="nav-section">{t("nav.manage")}</div>
    {manage.map(([to, label, Icon]) => <Link key={to} to={to} className="nav-link"><Icon size={17}/>{t(label)}</Link>)}
    <div className="sidebar-foot">
      {accounts.length > 1 && <label className="field">{t("account.label")}
        <select className="select" value={account} onChange={event => setAccount(event.target.value)}>
          <option value="all">{t("account.all")}</option>
          {accounts.map(item => <option key={item.key} value={item.key}>{item.name} ({KIND_NAMES[item.kind]})</option>)}
        </select></label>}
      <div className="privacy-note"><ShieldCheck size={14}/>{t("privacy.offline")}</div>
    </div>
  </nav>
}
