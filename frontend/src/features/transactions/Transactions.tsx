import { useEffect, useMemo, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useVirtualizer } from "@tanstack/react-virtual"
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Repeat, Split } from "lucide-react"
import type { Transaction } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { useFeedback } from "@/components/feedback"
import { Dot, Empty, PageHead } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import { useT } from "@/i18n"
import type { Books } from "@/lib/books"
import { type SortKey, type TxSearch, applySearch, firstOrder, matchedCents, sortRows } from "@/lib/filters"
import { useInfo, useTransactions } from "@/lib/api"
import { usePersisted } from "@/lib/books"
import { exportShown, shownIds } from "@/lib/exportShown"
import type { ResolvedView } from "@/lib/savedViews"
import { currencyNotice, formatDate, money } from "@/lib/format"
import { isSplit } from "@/lib/split"
import { categoryOf, foreignCurrencies, inEuro, payeeOf } from "@/lib/stats"
import { BulkBar } from "./BulkBar"
import { Drawer } from "./Drawer"
import { FilterBar, categoryOptions } from "./FilterBar"
import { SavedViews } from "./SavedViews"
import { useEditing } from "./useEditing"

// Matches .tx-row's CSS height; the virtualiser positions rows with it.
const ROW_HEIGHT = 56

export function Transactions() {
  return <WithBooks>{books => <TransactionsPage books={books}/>}</WithBooks>
}

function TransactionsPage({ books }: { books: Books }) {
  const t = useT()
  const search = useSearch({ from: "/transactions" })
  const navigate = useNavigate({ from: "/transactions" })
  const { txs, categories, ledger, recurring } = books
  const editing = useEditing(txs, categories)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [openId, setOpenId] = useState<number | null>(null)
  const info = useInfo()
  const allTxs = useTransactions()
  const [, setAccount] = usePersisted<string>("account", "all")
  const [exporting, setExporting] = useState(false)
  const { fail } = useFeedback()
  const client = useQueryClient()
  const anchor = useRef<number | null>(null)

  const update = (change: Partial<TxSearch>) => void navigate({ search: (previous: TxSearch) => ({ ...previous, ...change }), replace: true })
  const rows = useMemo(() => sortRows(applySearch(txs, search, recurring), search,
    id => categoryOf(id, ledger).name, payeeOf), [txs, search, recurring, ledger])
  const tags = useMemo(() => [...new Set(txs.flatMap(tx => tx.tags))].sort(), [txs])
  const currencies = useMemo(() => [...new Set(txs.map(tx => tx.currency))].sort(), [txs])
  const recurringIds =useMemo(() => new Set(recurring.filter(series => series.status !== "ignored").flatMap(series => series.transaction_ids)), [recurring])
  // A split booking found by a category filter adds only its matching parts, as the category figures do.
  const sums = useMemo(() => rows.reduce((acc, tx) => {
    if (!inEuro(tx)) return acc
    const cents = matchedCents(tx, search)
    if (cents > 0) acc.in += cents
    else acc.out -= cents
    return acc
  }, { in: 0, out: 0 }), [rows, search])
  const notice = useMemo(() => currencyNotice(foreignCurrencies(rows)), [rows])

  // Selection only ever holds visible rows, so bulk actions never touch hidden bookings.
  useEffect(() => {
    const visible = new Set(rows.map(tx => tx.id))
    setSelected(current => {
      const next = new Set([...current].filter(id => visible.has(id)))
      return next.size === current.size ? current : next
    })
  }, [rows])

  const scroller = useRef<HTMLDivElement>(null)
  const virtual = useVirtualizer({ count: rows.length, getScrollElement: () => scroller.current, estimateSize: () => ROW_HEIGHT, overscan: 12 })
  const open = rows.find(tx => tx.id === openId) ?? txs.find(tx => tx.id === openId)

  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setOpenId(null); setSelected(new Set()) }
    }
    window.addEventListener("keydown", keys)
    return () => window.removeEventListener("keydown", keys)
  }, [])

  function toggle(tx: Transaction, index: number, shift: boolean) {
    setSelected(current => {
      const next = new Set(current)
      if (shift && anchor.current !== null) {
        const [from, to] = [Math.min(anchor.current, index), Math.max(anchor.current, index)]
        rows.slice(from, to + 1).forEach(row => next.add(row.id))
      } else if (next.has(tx.id)) next.delete(tx.id)
      else next.add(tx.id)
      return next
    })
    anchor.current = index
  }

  const activeSort: SortKey = search.sort ?? "date"
  const activeOrder = search.order ?? firstOrder[activeSort]
  function sortBy(key: SortKey) {
    const order = key === activeSort ? (activeOrder === "asc" ? "desc" : "asc") : firstOrder[key]
    // Newest-first is the default, so it stays out of the address.
    const isDefault = key === "date" && order === "desc"
    update({ sort: isDefault ? undefined : key, order: isDefault ? undefined : order })
    scroller.current?.scrollTo({ top: 0 })
  }
  const header = (key: SortKey, className = "") => {
    const active = key === activeSort
    const Icon = !active ? ArrowUpDown : activeOrder === "asc" ? ArrowUp : ArrowDown
    return <span className={`sort-cell ${className}`} role="columnheader" aria-sort={active ? (activeOrder === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className={`sort ${active ? "active" : ""}`} onClick={() => sortBy(key)} title={t(`transactions.sortBy.${key}`)}>
        {t(`transactions.col.${key}`)}<Icon size={13} aria-hidden/></button>
    </span>
  }

  // A saved view replaces the whole address (not a merge: a leftover filter would narrow it) and the sidebar account.
  function openView(view: ResolvedView) {
    setAccount(view.account)
    void navigate({ search: view.search as never, replace: true })
    scroller.current?.scrollTo({ top: 0 })
  }

  // The whole ordered list, not the mounted rows: the file holds every displayed booking, offscreen ones too.
  async function exportRows() {
    setExporting(true)
    try {
      await exportShown(shownIds(rows), search)
    } catch (error) {
      fail(error)
      // The usual cause is a booking deleted since the list loaded; reload so the list matches the data again.
      await client.invalidateQueries()
    } finally {
      setExporting(false)
    }
  }

  const allSelected = rows.length > 0 && selected.size === rows.length
  const options = categoryOptions(categories)

  return <>
    <PageHead title={t("transactions.title")} subtitle={t("transactions.subtitle")}>
      <button type="button" className="btn" onClick={() => void exportRows()} disabled={rows.length === 0 || exporting}
        title={rows.length === 0 ? t("transactions.exportEmpty") : t("transactions.exportHint", { n: rows.length })}>
        <Download size={15}/>{t("transactions.export")}</button>
    </PageHead>
    <div className={`tx-layout ${open ? "with-drawer" : ""}`}>
      <section className="card tx-card" aria-label={t("transactions.bookings")}>
        <FilterBar search={search} update={update} categories={categories} tags={tags} currencies={currencies} earliest={books.earliest} latest={books.latest}/>
        {info.data && <SavedViews database={info.data} search={search} account={books.scope || "all"} accounts={books.accounts} categories={categories}
          tags={tags} allTxs={allTxs.data ?? txs} open={openView}/>}
        {selected.size > 0
          ? <BulkBar ids={[...selected]} categories={categories} tags={tags} editing={editing} clear={() => setSelected(new Set())}/>
          : <div className="filter-summary" role="status">
            <strong>{t("transactions.count", { n: rows.length })}</strong>
            <span>{t("transactions.in")} <b className="positive">{money(sums.in)}</b></span>
            <span>{t("transactions.out")} <b>{money(sums.out)}</b></span>
            <span>{t("transactions.net")} <b>{money(sums.in - sums.out, { sign: true })}</b></span>
            {notice && <span className="faint">{notice}</span>}
          </div>}
        <div className="tx-scroll" ref={scroller} role="table" aria-label={t("transactions.bookings")} aria-rowcount={rows.length}>
          <div className="tx-row tx-head" role="row">
            <input type="checkbox" aria-label={t("transactions.selectAll")} checked={allSelected}
              onChange={() => setSelected(allSelected ? new Set() : new Set(rows.map(tx => tx.id)))}/>
            {header("date", "tx-date")}{header("payee")}{header("category", "tx-category")}
            <span className="tx-tags" role="columnheader">{t("transactions.col.tags")}</span>{header("amount", "num")}
          </div>
          {rows.length === 0 && <Empty title={t("transactions.empty.title")}>{t("transactions.empty.hint")}</Empty>}
          <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
            {virtual.getVirtualItems().map(item => {
              const tx = rows[item.index]
              const category = categoryOf(tx.category_id, ledger)
              const matched = matchedCents(tx, search)
              return <div key={tx.id} role="row" aria-selected={selected.has(tx.id)} tabIndex={0}
                className={`tx-row ${tx.id === openId ? "open" : ""}`}
                style={{ position: "absolute", top: 0, left: 0, right: 0, transform: `translateY(${item.start}px)` }}
                onClick={() => setOpenId(tx.id === openId ? null : tx.id)}
                onKeyDown={event => { if (event.key === "Enter") setOpenId(tx.id) }}>
                <input type="checkbox" aria-label={t("transactions.selectRow", { payee: payeeOf(tx), date: tx.booking_date })} checked={selected.has(tx.id)}
                  onClick={event => { event.stopPropagation(); toggle(tx, item.index, event.shiftKey) }} onChange={() => undefined}/>
                <span className="tx-date muted num">{formatDate(tx.booking_date)}</span>
                <span className="tx-payee">
                  <strong>{payeeOf(tx)} {recurringIds.has(tx.id) && <Repeat size={12} className="faint" aria-label={t("transactions.recurring")}/>}</strong>
                  <small><span className="tx-date-inline">{formatDate(tx.booking_date)} · </span>{tx.purpose || tx.booking_text}</small>
                </span>
                <span className="tx-category">
                  {/* A split booking has no one category to pick here; the click opens the drawer, where its parts are edited. */}
                  {isSplit(tx) ? <span className="pill" title={t("transactions.split.pillTitle")}>
                    <Split size={12} aria-hidden/><span className="label">{t("transactions.split.pill", { n: new Set(tx.splits!.map(part => part.category_id)).size })}</span>
                  </span> : <Picker options={options} selected={tx.category_id == null ? [] : [String(tx.category_id)]} placeholder={t("transactions.chooseCategory")}
                    onSelect={value => void editing.setCategory([tx.id], Number(value))}
                    trigger={props => <button type="button" className={`pill ${tx.category_id == null ? "pill-empty" : ""}`}
                      title={tx.category_manual ? t("transactions.setByYou") : tx.category_id == null ? t("transactions.clickToChoose") : t("transactions.setByRule")} {...props}>
                      {tx.category_id != null && <Dot color={category.color}/>}<span className="label">{tx.category_id == null ? t("transactions.addCategory") : category.name}</span>
                    </button>}/>}
                </span>
                <span className="tx-tags">{tx.tags.map(tag => <span key={tag} className="tag">{tag}</span>)}</span>
                <span className={`tx-amount ${tx.amount_cents > 0 ? "positive" : ""}`}>{money(tx.amount_cents, { sign: true, currency: tx.currency })}
                  {matched !== tx.amount_cents && <small className="faint" style={{ display: "block", fontWeight: 400 }}>
                    {t("transactions.split.matched", { amount: money(matched, { sign: true, currency: tx.currency }) })}</small>}</span>
              </div>
            })}
          </div>
        </div>
      </section>
      {open && <>
        <div className="drawer-backdrop" aria-hidden onClick={() => setOpenId(null)}/>
        <Drawer tx={open} books={books} allTags={tags} editing={editing} close={() => setOpenId(null)} filterPayee={payee => update({ q: payee })}/>
      </>}
    </div>
  </>
}
