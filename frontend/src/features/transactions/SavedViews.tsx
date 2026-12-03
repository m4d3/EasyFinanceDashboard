import { useMemo, useState } from "react"
import { Bookmark, Check, Pencil, Trash2 } from "lucide-react"
import type { Account, Category, Transaction } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { t, useT } from "@/i18n"
import { usePersisted } from "@/lib/books"
import type { TxSearch } from "@/lib/filters"
import {
  MAX_NAME_LENGTH, MAX_ROLLING_MONTHS, type ResolvedView, type SavedView, type ViewPeriod, adoptLegacyViews, captureView, nameProblem,
  parseViews, removeView, renameView, resolveView, viewsKey,
} from "@/lib/savedViews"
import { storageKey } from "@/lib/storage"

interface Props {
  /** Names the database whose views are listed. */
  database: { database_id: string; data_folder: string; database_file: string }
  search: TxSearch
  account: string
  accounts: Account[]
  categories: Category[]
  tags: string[]
  /** Every booking of every account: a rolling period is anchored inside the view's own account. */
  allTxs: Transaction[]
  open: (view: ResolvedView) => void
}

/** What a reopened view names but the database lacks, as one sentence for the warning. */
function missingText(name: string, missing: ResolvedView["missing"]) {
  const items = [
    ...(missing.account ? [t("transactions.views.missingAccount", { name: missing.account })] : []),
    ...missing.categories.map(category => t("transactions.views.missingCategory", { name: category })),
    ...missing.tags.map(tag => t("transactions.views.missingTag", { name: tag })),
  ]
  return t("transactions.views.missing", { view: name, items: items.join(", ") })
}

/** Save the current filter, sort, account and period under a name; reopen, rename or delete a saved view. */
export function SavedViews({ database, search, account, accounts, categories, tags, allTxs, open }: Props) {
  const text = useT()
  const { notify, fail, confirm } = useFeedback()
  const key = viewsKey(database)
  // Before the read below, so the first render already shows the views saved under the old folder|file key.
  // It writes only once per database (the old entry is removed), so a repeated render changes nothing.
  useMemo(() => adoptLegacyViews(localStorage, storageKey, database), [database.database_id, database.data_folder, database.database_file])
  const [stored, store] = usePersisted<unknown>(key, [])
  const views = parseViews(stored)
  const [name, setName] = useState("")
  const [rolling, setRolling] = useState(false)
  const [months, setMonths] = useState(3)
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null)

  const problem = nameProblem(views, name)
  const problemText = problem === "taken" ? text("transactions.views.nameTaken") : problem === "tooLong" ? text("transactions.views.nameTooLong", { n: MAX_NAME_LENGTH }) : ""
  const monthsValid = Number.isInteger(months) && months >= 1 && months <= MAX_ROLLING_MONTHS

  function save() {
    const period: ViewPeriod = rolling ? { kind: "rolling", months } : { kind: "fixed" }
    store([...views, captureView(crypto.randomUUID(), name, search, account, period, { accounts, categories })])
    notify(text("transactions.views.saved", { name: name.trim() }))
    setName("")
  }

  function reopen(view: SavedView) {
    const resolved = resolveView(view, { accounts, categories, tags, txs: allTxs })
    open(resolved)
    const { missing } = resolved
    if (missing.account || missing.categories.length || missing.tags.length) fail(new Error(missingText(view.name, missing)))
  }

  async function remove(view: SavedView) {
    const ok = await confirm({ title: text("transactions.views.deleteTitle", { name: view.name }), confirm: text("transactions.views.deleteConfirm"),
      danger: true, body: text("transactions.views.deleteBody") })
    if (ok) store(removeView(views, view.id))
  }

  function finishRename() {
    if (!renaming) return
    if (nameProblem(views, renaming.name, renaming.id) === null) store(renameView(views, renaming.id, renaming.name))
    setRenaming(null)
  }

  return <div className="filters saved-views" role="group" aria-label={text("transactions.views.label")}>
    <span className="faint"><Bookmark size={14} aria-hidden/> {text("transactions.views.label")}</span>
    {views.length === 0 && <span className="faint">{text("transactions.views.none")}</span>}
    {views.map(view => renaming?.id === view.id
      ? <input key={view.id} className="input" autoFocus value={renaming.name} maxLength={MAX_NAME_LENGTH} aria-label={text("transactions.views.renameLabel", { name: view.name })}
        aria-invalid={nameProblem(views, renaming.name, view.id) !== null}
        onChange={event => setRenaming({ id: view.id, name: event.target.value })} onBlur={finishRename}
        onKeyDown={event => { if (event.key === "Enter") finishRename(); if (event.key === "Escape") setRenaming(null) }}/>
      : <span key={view.id} className="pill">
        <button type="button" className="btn ghost small" onClick={() => reopen(view)}
          title={view.period.kind === "rolling" ? text("transactions.views.rollingTitle", { n: view.period.months }) : text("transactions.views.openTitle")}>
          <span className="label">{view.name}</span>{view.period.kind === "rolling" && <small className="faint"> {text("transactions.views.rollingTag", { n: view.period.months })}</small>}</button>
        <button type="button" className="btn ghost small icon" aria-label={text("transactions.views.rename", { name: view.name })} onClick={() => setRenaming({ id: view.id, name: view.name })}><Pencil size={13}/></button>
        <button type="button" className="btn ghost small icon" aria-label={text("transactions.views.delete", { name: view.name })} onClick={() => void remove(view)}><Trash2 size={13}/></button>
      </span>)}
    <input className="input" value={name} maxLength={MAX_NAME_LENGTH} placeholder={text("transactions.views.namePlaceholder")} aria-label={text("transactions.views.nameLabel")}
      onChange={event => setName(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !problem && (!rolling || monthsValid)) save() }}/>
    <select className="select" value={rolling ? "rolling" : "fixed"} aria-label={text("transactions.views.periodLabel")} onChange={event => setRolling(event.target.value === "rolling")}>
      <option value="fixed">{text("transactions.views.periodFixed")}</option>
      <option value="rolling">{text("transactions.views.periodRolling")}</option>
    </select>
    {rolling && <label className="check">{text("transactions.views.months")}
      <input className="input" type="number" min={1} max={MAX_ROLLING_MONTHS} step={1} style={{ width: 80 }} value={months} aria-invalid={!monthsValid}
        aria-label={text("transactions.views.monthsLabel", { max: MAX_ROLLING_MONTHS })} onChange={event => setMonths(Number(event.target.value))}/></label>}
    <button type="button" className="btn" onClick={save} disabled={problem !== null || (rolling && !monthsValid)} title={problemText || text("transactions.views.saveTitle")}>
      <Check size={15}/>{text("transactions.views.save")}</button>
    {problemText && <span className="faint" role="status">{problemText}</span>}
  </div>
}
