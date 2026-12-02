import { Link } from "@tanstack/react-router"
import { CalendarDays, CalendarRange, FileUp, LayoutDashboard, ListFilter, Repeat, Settings, ShieldCheck, Tags, Wallet } from "lucide-react"
import { useAccounts, useTransactions } from "@/lib/api"
import { usePersisted } from "@/lib/books"
import { KIND_NAMES } from "@/lib/format"

const analysis = [
  ["/", "Overview", LayoutDashboard], ["/transactions", "Transactions", ListFilter], ["/monthly", "Monthly", CalendarDays],
  ["/yearly", "Yearly", CalendarRange], ["/recurring", "Recurring", Repeat],
] as const
const manage = [["/organize", "Categories & rules", Tags], ["/import", "Import", FileUp], ["/settings", "Settings", Settings]] as const

export function Sidebar() {
  const { data } = useTransactions()
  const [account, setAccount] = usePersisted<string>("account", "all")
  const { data: accounts = [] } = useAccounts()
  const open = (data ?? []).filter(tx => tx.category_id == null).length

  return <nav className="sidebar" aria-label="Main">
    <div className="brand"><span className="brand-mark"><Wallet size={17}/></span><span className="brand-name">Finance Dashboard</span></div>
    {analysis.map(([to, label, Icon]) => <Link key={to} to={to} className="nav-link" activeOptions={{ exact: to === "/" }}>
      <Icon size={17}/>{label}
      {to === "/transactions" && open > 0 && <span className="badge warn" title="Bookings without a category">{open}</span>}
    </Link>)}
    <div className="nav-section">Manage</div>
    {manage.map(([to, label, Icon]) => <Link key={to} to={to} className="nav-link"><Icon size={17}/>{label}</Link>)}
    <div className="sidebar-foot">
      {accounts.length > 1 && <label className="field">Account
        <select className="select" value={account} onChange={event => setAccount(event.target.value)}>
          <option value="all">All accounts</option>
          {accounts.map(item => <option key={item.key} value={item.key}>{item.name} ({KIND_NAMES[item.kind]})</option>)}
        </select></label>}
      <div className="privacy-note"><ShieldCheck size={14}/>Offline. Your data never leaves this computer.</div>
    </div>
  </nav>
}
