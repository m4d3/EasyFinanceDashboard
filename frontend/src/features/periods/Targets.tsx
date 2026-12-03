import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SpendingTarget } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card, Dot } from "@/components/ui"
import { t as translate, useT } from "@/i18n"
import { call, sdk } from "@/lib/api"
import type { Books } from "@/lib/books"
import { formatDate, money } from "@/lib/format"
import { type CategoryAmount, categoryOf } from "@/lib/stats"
import { type TargetRow, centsOf, targetRows } from "@/lib/spendingTarget"

const targetKey = ["targets"]

/** "€50.00 over" or "€70.00 left": the amount without a sign, the direction in words. */
export function targetStatusText(remaining: number) {
  return remaining < 0
    ? translate("periods.target.over", { amount: money(-remaining) })
    : translate("periods.target.left", { amount: money(remaining) })
}

function useTargets() {
  return useQuery({ queryKey: targetKey, staleTime: Infinity, queryFn: () => call<SpendingTarget[]>(sdk.listSpendingTargets()) })
}

/** A target change refreshes only the targets: nothing derived from bookings moves with it. */
function useTargetChange<Input>(run: (input: Input) => Promise<unknown>) {
  const client = useQueryClient()
  return useMutation({ mutationFn: run, onSettled: () => client.invalidateQueries({ queryKey: targetKey }) })
}

/** Household targets for the shown month: actual, target and what is left or over, per category. */
export function TargetsCard({ books, month, spending, usual, baselineMonths }:
  { books: Books; month: string; spending: CategoryAmount[]; usual: Map<number, number>; baselineMonths: number }) {
  const t = useT()
  const { fail, notify } = useFeedback()
  const targets = useTargets()
  const [editing, setEditing] = useState<number | null>(null)
  const save = useTargetChange((target: SpendingTarget) => call(sdk.setSpendingTarget({ body: target })))
  const remove = useTargetChange((target: SpendingTarget) =>
    call(sdk.deleteSpendingTarget({ path: { category_id: target.category_id, month: target.month } })))
  const title = t("periods.target.title")
  const name = formatDate(`${month}-01`, "monthLong")

  // A household target against one account's spending would read as "left" when it is not.
  if (books.scope) return <Card title={title}><p className="faint">{t("periods.target.allAccountsOnly")}</p></Card>
  if (targets.isPending) return <Card title={title}><p className="faint">{t("periods.target.loading")}</p></Card>
  if (targets.isError) return <Card title={title}><p className="faint">{t("periods.target.failed")}{" "}
    <button type="button" className="btn small" onClick={() => void targets.refetch()}>{t("periods.monthly.retry")}</button></p></Card>

  const rows = targetRows(targets.data, month, spending, usual, books.ledger)
  const set = (category_id: number, amount_cents: number) =>
    save.mutate({ category_id, month, amount_cents }, { onError: fail, onSuccess: () => setEditing(null) })
  const drop = (row: TargetRow) => remove.mutate({ category_id: row.id, month, amount_cents: row.target }, {
    onError: fail,
    // Removing is instant, so it can be taken back from the notice.
    onSuccess: () => notify(t("periods.target.removed", { category: row.name, month: name }),
      { label: t("periods.target.undo"), run: () => set(row.id, row.target) }),
  })
  const free = books.categories.filter(item => !item.excluded && !rows.some(row => row.id === item.id))

  return <Card title={title} hint={t("periods.target.hint", { month: name })}>
    <div className="rank-list">
      {rows.map(row => <div key={row.id} className="rank">
        <span className="rank-name"><Dot color={row.color}/><span>{row.name}</span></span>
        <span className={`rank-value ${row.remaining < 0 ? "negative" : "positive"}`}>{targetStatusText(row.remaining)}</span>
        <span className="rank-meta">{t("periods.target.figures", { actual: money(row.actual), target: money(row.target) })}
          {" · "}{t("periods.target.usual", { n: baselineMonths, amount: money(row.usual) })}</span>
        <span className="rank-meta" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {editing === row.id
            ? <AmountForm label={t("periods.target.amountFor", { category: row.name })} initial={row.target} busy={save.isPending}
              onSave={cents => set(row.id, cents)} onCancel={() => setEditing(null)}/>
            : <>
              <button type="button" className="btn small" onClick={() => setEditing(row.id)}>
                {t("periods.target.edit")}<span className="sr-only"> {row.name}</span></button>
              <button type="button" className="btn small" disabled={remove.isPending} onClick={() => drop(row)}>
                {t("periods.target.remove")}<span className="sr-only"> {row.name}</span></button>
            </>}
        </span>
      </div>)}
      {!rows.length && <p className="faint" style={{ margin: 0 }}>{t("periods.target.none", { month: name })}</p>}
    </div>
    {free.length > 0 && <NewTarget categories={free.map(item => ({ id: item.id, name: categoryOf(item.id, books.ledger).name }))}
      busy={save.isPending} onSave={set}/>}
  </Card>
}

function NewTarget({ categories, busy, onSave }:
  { categories: { id: number; name: string }[]; busy: boolean; onSave: (id: number, cents: number) => void }) {
  const t = useT()
  const sorted = [...categories].sort((a, b) => a.name.localeCompare(b.name))
  const [id, setId] = useState(sorted[0].id)
  const chosen = sorted.some(item => item.id === id) ? id : sorted[0].id
  return <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end", marginTop: 12 }}>
    <label className="field">{t("periods.category")}
      <select className="select" value={chosen} onChange={event => setId(Number(event.target.value))}>
        {sorted.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
    <AmountForm label={t("periods.target.amount")} initial={null} busy={busy} onSave={cents => onSave(chosen, cents)} visibleLabel/>
  </div>
}

/** The euro amount of a target; Save stays off until the entry reads as an amount of 0 or more. */
function AmountForm({ label, initial, busy, onSave, onCancel, visibleLabel }:
  { label: string; initial: number | null; busy: boolean; onSave: (cents: number) => void; onCancel?: () => void; visibleLabel?: boolean }) {
  const t = useT()
  const [text, setText] = useState(initial === null ? "" : String(initial / 100))
  const cents = centsOf(text)
  const input = <input className="input" type="number" inputMode="decimal" min={0} step={0.01} value={text} style={{ width: 120 }}
    aria-label={visibleLabel ? undefined : label} autoFocus={!visibleLabel} onChange={event => setText(event.target.value)}
    onKeyDown={event => { if (event.key === "Escape" && onCancel) onCancel() }}/>
  return <form style={{ display: "flex", gap: 6, alignItems: "end", flexWrap: "wrap" }}
    onSubmit={event => { event.preventDefault(); if (cents !== null) onSave(cents) }}>
    {visibleLabel ? <label className="field">{label}{input}</label> : input}
    <button type="submit" className="btn small" disabled={cents === null || busy}>{t("periods.target.save")}</button>
    {onCancel && <button type="button" className="btn small" onClick={onCancel}>{t("periods.target.cancel")}</button>}
  </form>
}
