import { useState } from "react"
import { Plus, X } from "lucide-react"
import type { Category, Transaction } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { Dot } from "@/components/ui"
import { useT } from "@/i18n"
import { categoryLabel } from "@/lib/categoryNames"
import { money } from "@/lib/format"
import { type DraftPart, MAX_PARTS, checkDraft, partCents, startDraft, typedText } from "@/lib/splitDraft"
import { categoryOptions } from "./FilterBar"
import type { useEditing } from "./useEditing"

interface Props {
  tx: Transaction
  categories: Category[]
  editing: ReturnType<typeof useEditing>
  /** Leave the editor: after a save the server took, or on Cancel. */
  done: () => void
}

/** One booking's parts as rows of a category and an amount, with what is still left to allocate. Save
 * stays off until the parts add up to the booking exactly, the rule the server checks again. */
export function SplitEditor({ tx, categories, editing, done }: Props) {
  const t = useT()
  const [draft, setDraft] = useState<DraftPart[]>(() => startDraft(tx))
  const [saving, setSaving] = useState(false)
  const check = checkDraft(draft, tx.amount_cents)
  const options = categoryOptions(categories)
  const byId = new Map(categories.map(category => [category.id, category]))
  const change = (index: number, part: Partial<DraftPart>) =>
    setDraft(rows => rows.map((row, at) => at === index ? { ...row, ...part } : row))
  const amount = (cents: number) => money(cents, { currency: tx.currency })
  const balance = check.left > 0 ? t("transactions.split.left", { amount: amount(check.left) })
    : check.left < 0 ? t("transactions.split.over", { amount: amount(-check.left) }) : t("transactions.split.balanced")
  const blocker = check.problem === "few" ? t("transactions.split.few")
    : check.problem === "unreadable" ? t("transactions.split.unreadable")
    : check.problem === "category" ? t("transactions.split.needsCategory") : ""

  async function save() {
    if (!check.parts) return
    setSaving(true)
    const saved = await editing.setSplit(tx, check.parts)
    setSaving(false)
    if (saved) done()
  }

  return <div className="stack" style={{ gap: 6 }} role="group" aria-label={t("transactions.split.editorLabel")}>
    <span className="faint">{t("transactions.split.hint")}</span>
    {draft.map((part, index) => {
      const category = part.category_id == null ? undefined : byId.get(part.category_id)
      return <div key={index} className="row">
        <Picker options={options} selected={part.category_id == null ? [] : [String(part.category_id)]} placeholder={t("transactions.chooseCategory")}
          onSelect={value => change(index, { category_id: Number(value) })}
          trigger={props => <button type="button" className={`pill ${category ? "" : "pill-empty"}`} title={t("transactions.split.category", { n: index + 1 })} {...props}>
            {category && <Dot color={category.color}/>}<span className="label">{category ? categoryLabel(category) : t("transactions.addCategory")}</span></button>}/>
        <input className="input num" inputMode="decimal" size={9} value={part.text} aria-invalid={part.text.trim() !== "" && partCents(part.text, tx.amount_cents) === null}
          aria-label={t("transactions.split.amount", { n: index + 1, currency: tx.currency })} onChange={event => change(index, { text: event.target.value })}/>
        <button type="button" className="btn ghost icon" disabled={draft.length <= 2} aria-label={t("transactions.split.removePart", { n: index + 1 })}
          onClick={() => setDraft(rows => rows.filter((_, at) => at !== index))}><X size={14}/></button>
      </div>
    })}
    <button type="button" className="btn small" style={{ justifySelf: "start" }} disabled={draft.length >= MAX_PARTS}
      onClick={() => setDraft(rows => [...rows, { category_id: null, text: check.left > 0 ? typedText(check.left) : "" }])}>
      <Plus size={14}/>{t("transactions.split.addPart")}</button>
    <span role="status" className={check.left === 0 ? "positive" : ""}>{balance}{blocker && <span className="faint"> {blocker}</span>}</span>
    <div className="row">
      <button type="button" className="btn primary small" disabled={!check.parts || saving} onClick={() => void save()}>{t("transactions.split.save")}</button>
      <button type="button" className="btn small" onClick={done}>{t("transactions.split.cancel")}</button>
    </div>
  </div>
}
