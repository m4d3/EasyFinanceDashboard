import { useEffect, useMemo, useRef, useState } from "react"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useVirtualizer } from "@tanstack/react-virtual"
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Repeat } from "lucide-react"
import type { Transaction } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { Dot, Empty, PageHead } from "@/components/ui"
import { WithBooks } from "@/components/WithBooks"
import type { Books } from "@/lib/books"
import { type SortKey, type TxSearch, applySearch, firstOrder, sortRows } from "@/lib/filters"
import { currencyNotice, formatDate, money, plural } from "@/lib/format"
import { categoryOf, foreignCurrencies, inEuro, payeeOf } from "@/lib/stats"
import { BulkBar } from "./BulkBar"
import { Drawer } from "./Drawer"
import { FilterBar, categoryOptions } from "./FilterBar"
import { useEditing } from "./useEditing"

// Matches .tx-row's CSS height; the virtualiser positions rows with it.
const ROW_HEIGHT = 56

export function Transactions() {
  return <WithBooks>{books => <TransactionsPage books={books}/>}</WithBooks>
}

function TransactionsPage({ books }: { books: Books }) {
  const search = useSearch({ from: "/transactions" })
  const navigate = useNavigate({ from: "/transactions" })
  const { txs, categories, ledger, recurring } = books
  const editing = useEditing(txs, categories)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [openId, setOpenId] = useState<number | null>(null)
  const anchor = useRef<number | null>(null)

  const update = (change: Partial<TxSearch>) => void navigate({ search: (previous: TxSearch) => ({ ...previous, ...change }), replace: true })
  const rows = useMemo(() => sortRows(applySearch(txs, search, recurring), search,
    id => categoryOf(id, ledger).name, payeeOf), [txs, search, recurring, ledger])
  const tags = useMemo(() => [...new Set(txs.flatMap(tx => tx.tags))].sort(), [txs])
  const recurringIds = useMemo(() => new Set(recurring.filter(series => series.status !== "ignored").flatMap(series => series.transaction_ids)), [recurring])
  const sums = useMemo(() => rows.reduce((acc, tx) => {
    if (!inEuro(tx)) return acc
    if (tx.amount_cents > 0) acc.in += tx.amount_cents
    else acc.out -= tx.amount_cents
    return acc
  }, { in: 0, out: 0 }), [rows])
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
  const header = (key: SortKey, label: string, className = "") => {
    const active = key === activeSort
    const Icon = !active ? ArrowUpDown : activeOrder === "asc" ? ArrowUp : ArrowDown
    return <span className={`sort-cell ${className}`} role="columnheader" aria-sort={active ? (activeOrder === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className={`sort ${active ? "active" : ""}`} onClick={() => sortBy(key)} title={`Sort by ${label.toLowerCase()}`}>
        {label}<Icon size={13} aria-hidden/></button>
    </span>
  }

  const allSelected = rows.length > 0 && selected.size === rows.length
  const options = categoryOptions(categories)

  return <>
    <PageHead title="Transactions" subtitle="Search, filter, sort, categorise and tag. Shift+click selects a range of rows.">
      <a className="btn" href="/api/export" download><Download size={15}/>Export CSV</a>
    </PageHead>
    <div className={`tx-layout ${open ? "with-drawer" : ""}`}>
      <section className="card tx-card" aria-label="Bookings">
        <FilterBar search={search} update={update} categories={categories} tags={tags} earliest={books.earliest} latest={books.latest}/>
        {selected.size > 0
          ? <BulkBar ids={[...selected]} categories={categories} tags={tags} editing={editing} clear={() => setSelected(new Set())}/>
          : <div className="filter-summary" role="status">
            <strong>{plural(rows.length, "booking")}</strong>
            <span>In <b className="positive">{money(sums.in)}</b></span>
            <span>Out <b>{money(sums.out)}</b></span>
            <span>Net <b>{money(sums.in - sums.out, { sign: true })}</b></span>
            {notice && <span className="faint">{notice}</span>}
          </div>}
        <div className="tx-scroll" ref={scroller} role="table" aria-label="Bookings" aria-rowcount={rows.length}>
          <div className="tx-row tx-head" role="row">
            <input type="checkbox" aria-label="Select all shown bookings" checked={allSelected}
              onChange={() => setSelected(allSelected ? new Set() : new Set(rows.map(tx => tx.id)))}/>
            {header("date", "Date", "tx-date")}{header("payee", "Payee")}{header("category", "Category", "tx-category")}
            <span className="tx-tags" role="columnheader">Tags</span>{header("amount", "Amount", "num")}
          </div>
          {rows.length === 0 && <Empty title="No bookings match">Change or clear the filters above.</Empty>}
          <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
            {virtual.getVirtualItems().map(item => {
              const tx = rows[item.index]
              const category = categoryOf(tx.category_id, ledger)
              return <div key={tx.id} role="row" aria-selected={selected.has(tx.id)} tabIndex={0}
                className={`tx-row ${tx.id === openId ? "open" : ""}`}
                style={{ position: "absolute", top: 0, left: 0, right: 0, transform: `translateY(${item.start}px)` }}
                onClick={() => setOpenId(tx.id === openId ? null : tx.id)}
                onKeyDown={event => { if (event.key === "Enter") setOpenId(tx.id) }}>
                <input type="checkbox" aria-label={`Select ${payeeOf(tx)} on ${tx.booking_date}`} checked={selected.has(tx.id)}
                  onClick={event => { event.stopPropagation(); toggle(tx, item.index, event.shiftKey) }} onChange={() => undefined}/>
                <span className="tx-date muted num">{formatDate(tx.booking_date)}</span>
                <span className="tx-payee">
                  <strong>{payeeOf(tx)} {recurringIds.has(tx.id) && <Repeat size={12} className="faint" aria-label="recurring"/>}</strong>
                  <small><span className="tx-date-inline">{formatDate(tx.booking_date)} · </span>{tx.purpose || tx.booking_text}</small>
                </span>
                <span className="tx-category">
                  <Picker options={options} selected={tx.category_id == null ? [] : [String(tx.category_id)]} placeholder="Choose category…"
                    onSelect={value => void editing.setCategory([tx.id], Number(value))}
                    trigger={props => <button type="button" className={`pill ${tx.category_id == null ? "pill-empty" : ""}`}
                      title={tx.category_manual ? "Set by you" : tx.category_id == null ? "Click to choose" : "Set by a rule"} {...props}>
                      {tx.category_id != null && <Dot color={category.color}/>}<span className="label">{tx.category_id == null ? "Add category" : category.name}</span>
                    </button>}/>
                </span>
                <span className="tx-tags">{tx.tags.map(tag => <span key={tag} className="tag">{tag}</span>)}</span>
                <span className={`tx-amount ${tx.amount_cents > 0 ? "positive" : ""}`}>{money(tx.amount_cents, { sign: true, currency: tx.currency })}</span>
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
