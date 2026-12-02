import { useEffect, useState } from "react"
import { Link } from "@tanstack/react-router"
import { Plus, Repeat, Search, Wand2, X } from "lucide-react"
import type { Transaction } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { Dot } from "@/components/ui"
import type { Books } from "@/lib/books"
import { formatDate, money } from "@/lib/format"
import { categoryOf, payeeOf } from "@/lib/stats"
import { chosenCategory, editOptions } from "./FilterBar"
import type { useEditing } from "./useEditing"

interface Props {
  tx: Transaction
  books: Books
  /** Every tag in use, sorted. */
  allTags: string[]
  editing: ReturnType<typeof useEditing>
  close: () => void
  filterPayee: (payee: string) => void
}

/** Every field of one booking, with category, tags and a private note. */
export function Drawer({ tx, books, allTags, editing, close, filterPayee }: Props) {
  const [note, setNote] = useState(tx.note)
  useEffect(() => setNote(tx.note), [tx.id, tx.note])
  const category = categoryOf(tx.category_id, books.ledger)
  const series = books.recurring.find(item => item.transaction_ids.includes(tx.id))
  const samePayee = tx.counterparty ? books.txs.filter(item => item.counterparty === tx.counterparty).length : 0

  const details: [string, string][] = [
    ["Booked", formatDate(tx.booking_date, "medium")],
    ["Value date", formatDate(tx.value_date, "medium")],
    ["Booking type", tx.booking_text],
    ["Purpose", tx.purpose],
    ["Payee IBAN", tx.counterparty_iban],
    ["Payee BIC", tx.counterparty_bic],
    ["Creditor ID", tx.creditor_id],
    ["Mandate", tx.mandate_ref],
    ["Balance after", tx.balance_cents == null ? "" : money(tx.balance_cents, { currency: tx.currency })],
    ["Bank note", tx.bank_note],
    ["Account", `${tx.account_name} ${tx.account_iban}`.trim()],
  ]

  return <aside className="card drawer" aria-label="Booking details">
    <div className="card-head">
      <h2>{payeeOf(tx)}</h2>
      <button type="button" className="btn ghost icon" aria-label="Close details" onClick={close}><X size={16}/></button>
    </div>
    <div className="card-body stack">
      <div className={`drawer-amount ${tx.amount_cents > 0 ? "positive" : ""}`}>{money(tx.amount_cents, { sign: true, currency: tx.currency })}</div>

      <div className="stack" style={{ gap: 6 }}>
        <span className="field">Category</span>
        <div className="row">
          <Picker options={editOptions(books.categories)}
            selected={tx.category_id == null ? [] : [String(tx.category_id)]} placeholder="Choose category…"
            onSelect={value => void editing.setCategory([tx.id], chosenCategory(value))}
            trigger={props => <button type="button" className={`pill ${tx.category_id == null ? "pill-empty" : ""}`} {...props}>
              {tx.category_id != null && <Dot color={category.color}/>}{tx.category_id == null ? "Add category" : category.name}</button>}/>
          <span className="faint">{tx.category_id == null ? "" : tx.category_manual ? "set by you" : "set by a rule"}</span>
        </div>
        {tx.counterparty && tx.category_id != null && samePayee > 1 &&
          <button type="button" className="btn small wrap" style={{ justifySelf: "start" }} onClick={() => void editing.createRule(tx.counterparty, tx.category_id!)}>
            <Wand2 size={14}/>Always use {category.name} for {tx.counterparty}</button>}
      </div>

      <div className="stack" style={{ gap: 6 }}>
        <span className="field">Tags</span>
        <div className="row">
          {tx.tags.map(tag => <span key={tag} className="tag">{tag}
            <button type="button" aria-label={`Remove tag ${tag}`} onClick={() => void editing.removeTag([tx.id], tag)}><X size={12}/></button></span>)}
          <Picker options={allTags.filter(tag => !tx.tags.includes(tag)).map(tag => ({ value: tag, label: tag }))} selected={[]}
            placeholder="Type a tag…" onSelect={tag => void editing.addTag([tx.id], tag)} onCreate={tag => void editing.addTag([tx.id], tag)}
            trigger={props => <button type="button" className="btn small" {...props}><Plus size={14}/>Tag</button>}/>
        </div>
      </div>

      <label className="field">Note (only stored in this app)
        <textarea className="input" rows={2} maxLength={500} value={note} onChange={event => setNote(event.target.value)}
          onBlur={() => { if (note !== tx.note) void editing.setNote(tx.id, note) }}/>
      </label>

      {series && <Link to="/transactions" search={{ recurring: series.key }} className="insight">
        <span className="insight-icon info"><Repeat size={15}/></span>
        <span><strong>Recurring {series.cadence}</strong><p>{money(series.typical_amount_cents, { sign: true })} · next around {formatDate(series.next_date, "medium")}</p></span>
      </Link>}

      <dl className="details">
        {details.filter(([, value]) => value).map(([label, value]) => <div key={label} style={{ display: "contents" }}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      {samePayee > 1 && <button type="button" className="btn" onClick={() => filterPayee(tx.counterparty)}>
        <Search size={15}/>Show all {samePayee} bookings from this payee</button>}
    </div>
  </aside>
}
