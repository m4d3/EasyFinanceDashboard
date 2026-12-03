import { useEffect, useState } from "react"
import { Link } from "@tanstack/react-router"
import { Plus, Repeat, Search, Split, Wand2, X } from "lucide-react"
import type { Transaction } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { Dot } from "@/components/ui"
import { useT } from "@/i18n"
import type { Books } from "@/lib/books"
import { cadenceLabel, formatDate, money } from "@/lib/format"
import { isSplit } from "@/lib/split"
import { categoryOf, payeeOf } from "@/lib/stats"
import { chosenCategory, editOptions } from "./FilterBar"
import { recurringAmount } from "./recurringAmount"
import { SplitEditor } from "./SplitEditor"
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
  const t = useT()
  const [note, setNote] = useState(tx.note)
  useEffect(() => setNote(tx.note), [tx.id, tx.note])
  const [splitting, setSplitting] = useState(false)
  useEffect(() => setSplitting(false), [tx.id])
  const split = isSplit(tx)
  const category = categoryOf(tx.category_id, books.ledger)
  const series = books.recurring.find(item => item.transaction_ids.includes(tx.id))
  const samePayee = tx.counterparty ? books.txs.filter(item => item.counterparty === tx.counterparty).length : 0

  const details: [string, string][] = [
    [t("transactions.detail.booked"), formatDate(tx.booking_date, "medium")],
    [t("transactions.detail.valueDate"), formatDate(tx.value_date, "medium")],
    [t("transactions.detail.bookingType"), tx.booking_text],
    [t("transactions.detail.purpose"), tx.purpose],
    [t("transactions.detail.payeeIban"), tx.counterparty_iban],
    [t("transactions.detail.payeeBic"), tx.counterparty_bic],
    [t("transactions.detail.creditorId"), tx.creditor_id],
    [t("transactions.detail.mandate"), tx.mandate_ref],
    [t("transactions.detail.balanceAfter"), tx.balance_cents == null ? "" : money(tx.balance_cents, { currency: tx.currency })],
    [t("transactions.detail.bankNote"), tx.bank_note],
    [t("transactions.detail.account"), `${tx.account_name} ${tx.account_iban}`.trim()],
  ]

  return <aside className="card drawer" aria-label={t("transactions.drawer.label")}>
    <div className="card-head">
      <h2>{payeeOf(tx)}</h2>
      <button type="button" className="btn ghost icon" aria-label={t("transactions.drawer.close")} onClick={close}><X size={16}/></button>
    </div>
    <div className="card-body stack">
      <div className={`drawer-amount ${tx.amount_cents > 0 ? "positive" : ""}`}>{money(tx.amount_cents, { sign: true, currency: tx.currency })}</div>

      <div className="stack" style={{ gap: 6 }}>
        <span className="field">{t("transactions.drawer.category")}</span>
        {splitting ? <SplitEditor tx={tx} categories={books.categories} editing={editing} done={() => setSplitting(false)}/>
          : split ? <>
            {/* The parts replace the booking's own category in every category figure, so only they show. */}
            <ul className="stack" style={{ gap: 4, listStyle: "none", margin: 0, padding: 0 }}>
              {tx.splits!.map((part, index) => {
                const partCategory = categoryOf(part.category_id, books.ledger)
                return <li key={index} className="row" style={{ justifyContent: "space-between" }}>
                  <span className="row"><Dot color={partCategory.color}/>{partCategory.name}</span>
                  <span className="num">{money(part.amount_cents, { sign: true, currency: tx.currency })}</span></li>
              })}
            </ul>
            <div className="row">
              <button type="button" className="btn small" onClick={() => setSplitting(true)}><Split size={14}/>{t("transactions.split.edit")}</button>
              <button type="button" className="btn small" onClick={() => void editing.removeSplit(tx)}><X size={14}/>{t("transactions.split.remove")}</button>
            </div>
          </> : <div className="row">
            <Picker options={editOptions(books.categories)}
              selected={tx.category_id == null ? [] : [String(tx.category_id)]} placeholder={t("transactions.chooseCategory")}
              onSelect={value => void editing.setCategory([tx.id], chosenCategory(value))}
              trigger={props => <button type="button" className={`pill ${tx.category_id == null ? "pill-empty" : ""}`} {...props}>
                {tx.category_id != null && <Dot color={category.color}/>}{tx.category_id == null ? t("transactions.addCategory") : category.name}</button>}/>
            <span className="faint">{tx.category_id == null ? "" : tx.category_manual ? t("transactions.drawer.setByYou") : t("transactions.drawer.setByRule")}</span>
            <button type="button" className="btn small" title={t("transactions.split.startTitle")} onClick={() => setSplitting(true)}>
              <Split size={14}/>{t("transactions.split.start")}</button>
          </div>}
        {!split && !splitting && tx.counterparty && tx.category_id != null && samePayee > 1 &&
          <button type="button" className="btn small wrap" style={{ justifySelf: "start" }} onClick={() => void editing.createRule(tx.counterparty, tx.category_id!)}>
            <Wand2 size={14}/>{t("transactions.drawer.alwaysUse", { category: category.name, payee: tx.counterparty })}</button>}
      </div>

      <div className="stack" style={{ gap: 6 }}>
        <span className="field">{t("transactions.drawer.tags")}</span>
        <div className="row">
          {tx.tags.map(tag => <span key={tag} className="tag">{tag}
            <button type="button" aria-label={t("transactions.drawer.removeTag", { tag })} onClick={() => void editing.removeTag([tx.id], tag)}><X size={12}/></button></span>)}
          <Picker options={allTags.filter(tag => !tx.tags.includes(tag)).map(tag => ({ value: tag, label: tag }))} selected={[]}
            placeholder={t("transactions.drawer.tagPlaceholder")} onSelect={tag => void editing.addTag([tx.id], tag)} onCreate={tag => void editing.addTag([tx.id], tag)}
            trigger={props => <button type="button" className="btn small" {...props}><Plus size={14}/>{t("transactions.drawer.addTag")}</button>}/>
        </div>
      </div>

      <label className="field">{t("transactions.drawer.note")}
        <textarea className="input" rows={2} maxLength={500} value={note} onChange={event => setNote(event.target.value)}
          onBlur={() => { if (note !== tx.note) void editing.setNote(tx.id, note) }}/>
      </label>

      {series && <Link to="/transactions" search={{ recurring: series.key }} className="insight">
        <span className="insight-icon info"><Repeat size={15}/></span>
        <span><strong>{t("transactions.drawer.recurring", { cadence: cadenceLabel(series.cadence) })}</strong>
          <p>{t("transactions.drawer.next", { amount: recurringAmount(series), date: formatDate(series.next_date, "medium") })}</p></span>
      </Link>}

      <dl className="details">
        {details.filter(([, value]) => value).map(([label, value]) => <div key={label} style={{ display: "contents" }}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      {samePayee > 1 && <button type="button" className="btn" onClick={() => filterPayee(tx.counterparty)}>
        <Search size={15}/>{t("transactions.drawer.samePayee", { n: samePayee })}</button>}
    </div>
  </aside>
}
