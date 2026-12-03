import { useState } from "react"
import { Link } from "@tanstack/react-router"
import { Plus, Trash2 } from "lucide-react"
import type { Category } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Failure, Loading } from "@/components/ui"
import { useT } from "@/i18n"
import { call, sdk, useCategories, useDataMutation } from "@/lib/api"

// The dataviz reference palette's eight categorical hues plus a neutral grey.
export const SWATCHES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647", "#8a8f98"]

type Draft = { name: string; group: string; color: string; excluded: boolean }

export function CategoriesPanel() {
  const t = useT()
  const categories = useCategories()
  const { confirm, fail, notify } = useFeedback()
  const save = useDataMutation(({ id, body }: { id?: number; body: Draft }) =>
    call(id ? sdk.updateCategory({ path: { category_id: id }, body }) : sdk.createCategory({ body })))
  const remove = useDataMutation((id: number) => call(sdk.deleteCategory({ path: { category_id: id } })))
  const [draft, setDraft] = useState<Draft>({ name: "", group: "", color: SWATCHES[0], excluded: false })

  if (categories.isPending) return <Loading what={t("organize.categories.loading")}/>
  if (categories.error) return <Failure error={categories.error} retry={() => void categories.refetch()}/>
  const list = categories.data
  const groups = [...new Set(list.map(category => category.group))].sort()

  function update(category: Category, change: Partial<Draft>) {
    save.mutate({ id: category.id, body: { name: category.name, group: category.group, color: category.color, excluded: category.excluded, ...change } },
      { onError: fail })
  }

  async function destroy(category: Category) {
    const ok = await confirm({ title: t("organize.categories.deleteTitle", { name: category.name }), confirm: t("organize.categories.deleteConfirm"), danger: true,
      body: t("organize.categories.deleteBody", { n: category.transaction_count }) })
    if (ok) remove.mutate(category.id, { onError: fail, onSuccess: () => notify(t("organize.categories.deleted", { name: category.name })) })
  }

  return <div className="grid grid-3">
    <Card className="span-2" title={t("organize.categories.title", { n: list.length })} hint={t("organize.categories.hint")}>
      <div className="scroll-x">
        <table className="table">
          <thead><tr><th>{t("organize.categories.colour")}</th><th>{t("organize.categories.name")}</th><th>{t("organize.categories.group")}</th><th className="num">{t("organize.categories.bookings")}</th><th>{t("organize.categories.excluded")}</th><th/></tr></thead>
          <tbody>{[...list].sort((a, b) => a.group.localeCompare(b.group) || a.name.localeCompare(b.name)).map(category => <tr key={category.id}>
            <td><ColorPicker value={category.color} onChange={color => update(category, { color })}/></td>
            <td><InlineText label={t("organize.categories.nameLabel")} value={category.name} onSave={name => update(category, { name })}/></td>
            <td><InlineText label={t("organize.categories.group")} value={category.group} list="category-groups" onSave={group => update(category, { group })}/></td>
            <td className="num"><Link to="/transactions" search={{ categories: [category.id] }}>{category.transaction_count}</Link></td>
            <td><label className="check"><input type="checkbox" checked={category.excluded} onChange={event => update(category, { excluded: event.target.checked })}/>
              <span className="sr-only">{t("organize.categories.excludeLabel", { name: category.name })}</span></label></td>
            <td className="num"><button type="button" className="btn small icon ghost danger" aria-label={t("organize.categories.deleteLabel", { name: category.name })} onClick={() => void destroy(category)}><Trash2 size={15}/></button></td>
          </tr>)}</tbody>
        </table>
      </div>
      <datalist id="category-groups">{groups.map(group => <option key={group} value={group}/>)}</datalist>
    </Card>
    <Card title={t("organize.categories.new")}>
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        save.mutate({ body: draft }, { onError: fail, onSuccess: () => { notify(t("organize.categories.created", { name: draft.name })); setDraft({ ...draft, name: "" }) } })
      }}>
        <label className="field">{t("organize.categories.name")}<input className="input" required maxLength={60} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })}/></label>
        <label className="field">{t("organize.categories.group")}<input className="input" list="category-groups" maxLength={40} placeholder={t("organize.categories.groupPlaceholder")} value={draft.group}
          onChange={event => setDraft({ ...draft, group: event.target.value })}/></label>
        <div className="field">{t("organize.categories.colour")}<ColorPicker value={draft.color} onChange={color => setDraft({ ...draft, color })} expanded/></div>
        <label className="check"><input type="checkbox" checked={draft.excluded} onChange={event => setDraft({ ...draft, excluded: event.target.checked })}/>
          {t("organize.categories.excludeFromTotals")}</label>
        <button type="submit" className="btn primary" disabled={!draft.name.trim() || save.isPending}><Plus size={15}/>{t("organize.categories.add")}</button>
      </form>
    </Card>
  </div>
}

function ColorPicker({ value, onChange, expanded }: { value: string; onChange: (color: string) => void; expanded?: boolean }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  if (!expanded && !open) return <button type="button" className="swatch" style={{ background: value }} aria-label={t("organize.categories.changeColour")} onClick={() => setOpen(true)}/>
  return <div className="swatches" role="group" aria-label={t("organize.categories.colour")} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false) }}>
    {SWATCHES.map(color => <button key={color} type="button" className="swatch" style={{ background: color }} aria-pressed={color === value}
      aria-label={color} autoFocus={!expanded && color === value} onClick={() => { onChange(color); setOpen(false) }}/>)}
  </div>
}

export function InlineText({ value, onSave, label, list }: { value: string; onSave: (value: string) => void; label: string; list?: string }) {
  const [text, setText] = useState(value)
  const [editing, setEditing] = useState(false)
  if (!editing) return <button type="button" className="btn ghost small" style={{ marginLeft: -8 }} onClick={() => { setText(value); setEditing(true) }}>{value}</button>
  const commit = () => {
    setEditing(false)
    if (text.trim() && text.trim() !== value) onSave(text.trim())
  }
  return <input className="input" aria-label={label} autoFocus value={text} list={list} maxLength={60} onChange={event => setText(event.target.value)}
    onBlur={commit} onKeyDown={event => { if (event.key === "Enter") commit(); if (event.key === "Escape") setEditing(false) }}/>
}
