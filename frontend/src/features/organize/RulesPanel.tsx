import { useEffect, useState } from "react"
import { Pencil, Plus, Trash2, X } from "lucide-react"
import type { Rule, RuleInput } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Dot, Failure, Loading } from "@/components/ui"
import { call, sdk, useCategories, useDataMutation, useRules } from "@/lib/api"
import { plural } from "@/lib/format"

const fields = [["any", "Any text"], ["counterparty", "Payee"], ["purpose", "Purpose"], ["booking_text", "Booking type"], ["counterparty_iban", "Payee IBAN"]] as const
const matchTypes = [["contains", "contains"], ["equals", "is exactly"], ["starts_with", "starts with"], ["regex", "matches regex"]] as const
const directions = [["any", "in and out"], ["out", "money out"], ["in", "money in"]] as const
const label = <T extends string>(options: readonly (readonly [T, string])[], value: T) => options.find(([key]) => key === value)?.[1] ?? value
// Wait for a pause in typing before asking the server how many bookings match.
const PREVIEW_DELAY_MS = 250

const blank: RuleInput = { pattern: "", field: "counterparty", match_type: "contains", direction: "any", category_id: null, tags: [], enabled: true }

export function RulesPanel() {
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

  if (rules.isPending || categories.isPending) return <Loading what="rules"/>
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
      onSuccess: () => { notify(editingId ? "Rule saved and applied." : "Rule created and applied to all bookings."); edit(null) },
    })
  }

  async function destroy(rule: Rule) {
    const ok = await confirm({ title: "Delete this rule?", confirm: "Delete rule", danger: true,
      body: `Bookings it sorted fall back to the next matching rule or become uncategorised. Your manual choices stay. This cannot be undone.` })
    if (ok) remove.mutate(rule.id, { onError: fail, onSuccess: () => notify("Rule deleted.") })
  }

  function toggle(rule: Rule) {
    save.mutate({ id: rule.id, body: { ...rule, enabled: !rule.enabled } }, { onError: fail })
  }

  return <div className="grid grid-3">
    <Card className="span-2" title={plural(rules.data.length, "rule")} hint="Checked top to bottom; the first rule with a category wins. Tags of every matching rule are added.">
      <div className="scroll-x" style={{ maxHeight: "calc(100vh - 260px)", overflow: "auto" }}>
        <table className="table">
          <thead><tr><th>On</th><th>When</th><th>Then</th><th/></tr></thead>
          <tbody>{rules.data.map(rule => {
            const category = rule.category_id ? byId.get(rule.category_id) : undefined
            return <tr key={rule.id} style={{ opacity: rule.enabled ? 1 : .5 }}>
              <td><input type="checkbox" checked={rule.enabled} aria-label={`Rule ${rule.pattern} enabled`} onChange={() => toggle(rule)}/></td>
              <td>{label(fields, rule.field ?? "any")} {label(matchTypes, rule.match_type ?? "contains")} <b>“{rule.pattern}”</b>
                {rule.direction !== "any" && <span className="faint"> · {label(directions, rule.direction ?? "any")}</span>}</td>
              <td><div className="row">{category && <span className="pill"><Dot color={category.color}/>{category.name}</span>}
                {rule.tags?.map(tag => <span key={tag} className="tag">{tag}</span>)}</div></td>
              <td className="num" style={{ whiteSpace: "nowrap" }}>
                <button type="button" className="btn small icon ghost" aria-label={`Edit rule ${rule.pattern}`}
                  onClick={() => edit(rule)}><Pencil size={15}/></button>
                <button type="button" className="btn small icon ghost danger" aria-label={`Delete rule ${rule.pattern}`} onClick={() => void destroy(rule)}><Trash2 size={15}/></button>
              </td>
            </tr>
          })}</tbody>
        </table>
      </div>
    </Card>
    <Card title={editingId ? "Edit rule" : "New rule"} actions={editingId && <button type="button" className="btn small ghost" onClick={() => edit(null)}><X size={14}/>Cancel</button>}>
      <form className="stack" onSubmit={event => { event.preventDefault(); submit() }}>
        <label className="field">When
          <select className="select" value={draft.field} onChange={event => setDraft({ ...draft, field: event.target.value as RuleInput["field"] })}>
            {fields.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></label>
        <div className="row">
          <select className="select" aria-label="Match type" value={draft.match_type} onChange={event => setDraft({ ...draft, match_type: event.target.value as RuleInput["match_type"] })}>
            {matchTypes.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select>
          <input className="input" style={{ flex: 1 }} required maxLength={200} placeholder="e.g. rewe" aria-label="Pattern"
            value={draft.pattern} onChange={event => setDraft({ ...draft, pattern: event.target.value })}/>
        </div>
        <label className="field">For
          <select className="select" value={draft.direction} onChange={event => setDraft({ ...draft, direction: event.target.value as RuleInput["direction"] })}>
            {directions.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></label>
        <label className="field">Set category
          <select className="select" value={draft.category_id ?? ""} onChange={event => setDraft({ ...draft, category_id: event.target.value ? Number(event.target.value) : null })}>
            <option value="">— none, tags only —</option>
            {[...categories.data].sort((a, b) => a.name.localeCompare(b.name)).map(category => <option key={category.id} value={category.id}>{category.name}</option>)}
          </select></label>
        <label className="field">Add tags (comma separated)
          <input className="input" placeholder="e.g. holiday, car" value={tagText}
            onChange={event => {
              setTagText(event.target.value)
              setDraft({ ...draft, tags: event.target.value.split(",").map(tag => tag.trim()).filter(Boolean) })
            }}/></label>
        <p className="muted" role="status" style={{ margin: 0 }}>
          {preview ? <>Matches <b>{plural(preview.matches, "booking")}</b>{preview.sample.length > 0 && <>: {preview.sample.slice(0, 6).join(", ")}{preview.sample.length > 6 && " …"}</>}</>
            : "Type a pattern to see how many bookings it matches."}</p>
        <button type="submit" className="btn primary" disabled={!draft.pattern.trim() || save.isPending || (!draft.category_id && !draft.tags?.length)}>
          <Plus size={15}/>{editingId ? "Save rule" : "Create rule"}</button>
      </form>
    </Card>
  </div>
}
