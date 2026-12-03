import { useEffect, useState } from "react"
import { Pencil, Plus, Trash2, X } from "lucide-react"
import type { Rule, RuleInput } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Dot, Failure, Loading } from "@/components/ui"
import { type MessageKey, useT } from "@/i18n"
import { call, sdk, useCategories, useDataMutation, useRules } from "@/lib/api"
import { categoryLabel } from "@/lib/categoryNames"

const fields = [["any", "organize.rules.field.any"], ["counterparty", "organize.rules.field.counterparty"], ["purpose", "organize.rules.field.purpose"],
  ["booking_text", "organize.rules.field.booking_text"], ["counterparty_iban", "organize.rules.field.counterparty_iban"]] as const
const matchTypes = [["contains", "organize.rules.match.contains"], ["equals", "organize.rules.match.equals"], ["starts_with", "organize.rules.match.starts_with"],
  ["regex", "organize.rules.match.regex"]] as const
const directions = [["any", "organize.rules.direction.any"], ["out", "organize.rules.direction.out"], ["in", "organize.rules.direction.in"]] as const
const label = <T extends string>(t: ReturnType<typeof useT>, options: readonly (readonly [T, MessageKey])[], value: T) => {
  const key = options.find(([option]) => option === value)?.[1]
  return key ? t(key) : value
}
// Wait for a pause in typing before asking the server how many bookings match.
const PREVIEW_DELAY_MS = 250

const blank: RuleInput = { pattern: "", field: "counterparty", match_type: "contains", direction: "any", category_id: null, tags: [], enabled: true }

export function RulesPanel() {
  const t = useT()
  const rules = useRules()
  const categories = useCategories()
  const { confirm, fail, notify } = useFeedback()
  const [draft, setDraft] = useState<RuleInput>(blank)
  const [editingId, setEditingId] = useState<number | null>(null)
  // The tag field shows what was typed; rebuilt from the parsed list it would swallow every "," and
  // trailing space as they are typed, and a second or multi-word tag could not be entered.
  const [tagText, setTagText] = useState("")
  const [preview, setPreview] = useState<{ matches: number; sample: string[] } | null>(null)
  const save = useDataMutation(({ id, body }: { id: number | null; body: RuleInput }) =>
    call(id ? sdk.updateRule({ path: { rule_id: id }, body }) : sdk.createRule({ body })))
  const remove = useDataMutation((id: number) => call(sdk.deleteRule({ path: { rule_id: id } })))

  useEffect(() => {
    if (!draft.pattern?.trim()) { setPreview(null); return }
    const timer = setTimeout(() => {
      call(sdk.testRule({ body: draft })).then(setPreview, () => setPreview(null))
    }, PREVIEW_DELAY_MS)
    return () => clearTimeout(timer)
  }, [draft])

  if (rules.isPending || categories.isPending) return <Loading what={t("organize.rules.loading")}/>
  if (rules.error || categories.error) return <Failure error={rules.error ?? categories.error}/>
  const byId = new Map(categories.data.map(category => [category.id, category]))

  /** Load a rule into the form, or empty the form for a new one. */
  function edit(rule: Rule | null) {
    setEditingId(rule?.id ?? null)
    setDraft(rule ? { pattern: rule.pattern, field: rule.field, match_type: rule.match_type, direction: rule.direction,
      category_id: rule.category_id, tags: rule.tags, enabled: rule.enabled } : blank)
    setTagText(rule?.tags?.join(", ") ?? "")
  }

  function submit() {
    save.mutate({ id: editingId, body: { ...draft, pattern: draft.pattern.trim() } }, {
      onError: fail,
      onSuccess: () => { notify(t(editingId ? "organize.rules.saved" : "organize.rules.createdApplied")); edit(null) },
    })
  }

  async function destroy(rule: Rule) {
    const ok = await confirm({ title: t("organize.rules.deleteTitle"), confirm: t("organize.rules.deleteConfirm"), danger: true,
      body: t("organize.rules.deleteBody") })
    if (ok) remove.mutate(rule.id, { onError: fail, onSuccess: () => notify(t("organize.rules.deleted")) })
  }

  function toggle(rule: Rule) {
    save.mutate({ id: rule.id, body: { ...rule, enabled: !rule.enabled } }, { onError: fail })
  }

  return <div className="grid grid-3">
    <Card className="span-2" title={t("organize.rules.title", { n: rules.data.length })} hint={t("organize.rules.hint")}>
      <div className="scroll-x" style={{ maxHeight: "calc(100vh - 260px)", overflow: "auto" }}>
        <table className="table">
          <thead><tr><th>{t("organize.rules.on")}</th><th>{t("organize.rules.when")}</th><th>{t("organize.rules.then")}</th><th/></tr></thead>
          <tbody>{rules.data.map(rule => {
            const category = rule.category_id ? byId.get(rule.category_id) : undefined
            return <tr key={rule.id} style={{ opacity: rule.enabled ? 1 : .5 }}>
              <td><input type="checkbox" checked={rule.enabled} aria-label={t("organize.rules.enabledLabel", { pattern: rule.pattern })} onChange={() => toggle(rule)}/></td>
              <td>{label(t, fields, rule.field ?? "any")} {label(t, matchTypes, rule.match_type ?? "contains")} <b>“{rule.pattern}”</b>
                {rule.direction !== "any" && <span className="faint"> · {label(t, directions, rule.direction ?? "any")}</span>}</td>
              <td><div className="row">{category && <span className="pill"><Dot color={category.color}/>{categoryLabel(category)}</span>}
                {rule.tags?.map(tag => <span key={tag} className="tag">{tag}</span>)}</div></td>
              <td className="num" style={{ whiteSpace: "nowrap" }}>
                <button type="button" className="btn small icon ghost" aria-label={t("organize.rules.editLabel", { pattern: rule.pattern })}
                  onClick={() => edit(rule)}><Pencil size={15}/></button>
                <button type="button" className="btn small icon ghost danger" aria-label={t("organize.rules.deleteLabel", { pattern: rule.pattern })} onClick={() => void destroy(rule)}><Trash2 size={15}/></button>
              </td>
            </tr>
          })}</tbody>
        </table>
      </div>
    </Card>
    <Card title={t(editingId ? "organize.rules.edit" : "organize.rules.new")} actions={editingId && <button type="button" className="btn small ghost" onClick={() => edit(null)}><X size={14}/>{t("organize.rules.cancel")}</button>}>
      <form className="stack" onSubmit={event => { event.preventDefault(); submit() }}>
        <label className="field">{t("organize.rules.when")}
          <select className="select" value={draft.field} onChange={event => setDraft({ ...draft, field: event.target.value as RuleInput["field"] })}>
            {fields.map(([key, text]) => <option key={key} value={key}>{t(text)}</option>)}</select></label>
        <div className="row">
          <select className="select" aria-label={t("organize.rules.matchType")} value={draft.match_type} onChange={event => setDraft({ ...draft, match_type: event.target.value as RuleInput["match_type"] })}>
            {matchTypes.map(([key, text]) => <option key={key} value={key}>{t(text)}</option>)}</select>
          <input className="input" style={{ flex: 1 }} required maxLength={200} placeholder={t("organize.rules.patternPlaceholder")} aria-label={t("organize.rules.pattern")}
            value={draft.pattern} onChange={event => setDraft({ ...draft, pattern: event.target.value })}/>
        </div>
        <label className="field">{t("organize.rules.for")}
          <select className="select" value={draft.direction} onChange={event => setDraft({ ...draft, direction: event.target.value as RuleInput["direction"] })}>
            {directions.map(([key, text]) => <option key={key} value={key}>{t(text)}</option>)}</select></label>
        <label className="field">{t("organize.rules.setCategory")}
          <select className="select" value={draft.category_id ?? ""} onChange={event => setDraft({ ...draft, category_id: event.target.value ? Number(event.target.value) : null })}>
            <option value="">{t("organize.rules.noCategory")}</option>
            {categories.data.map(category => ({ id: category.id, label: categoryLabel(category) })).sort((a, b) => a.label.localeCompare(b.label))
              .map(category => <option key={category.id} value={category.id}>{category.label}</option>)}
          </select></label>
        <label className="field">{t("organize.rules.addTags")}
          <input className="input" placeholder={t("organize.rules.tagsPlaceholder")} value={tagText}
            onChange={event => {
              setTagText(event.target.value)
              setDraft({ ...draft, tags: event.target.value.split(",").map(tag => tag.trim()).filter(Boolean) })
            }}/></label>
        <p className="muted" role="status" style={{ margin: 0 }}>
          {preview ? <>{t("organize.rules.matches")} <b>{t("organize.rules.matchCount", { n: preview.matches })}</b>{preview.sample.length > 0 && <>: {preview.sample.slice(0, 6).join(", ")}{preview.sample.length > 6 && " …"}</>}</>
            : t("organize.rules.matchesHint")}</p>
        <button type="submit" className="btn primary" disabled={!draft.pattern.trim() || save.isPending || (!draft.category_id && !draft.tags?.length)}>
          <Plus size={15}/>{t(editingId ? "organize.rules.save" : "organize.rules.create")}</button>
      </form>
    </Card>
  </div>
}
