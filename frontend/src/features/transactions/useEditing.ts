import { useQueryClient } from "@tanstack/react-query"
import type { Category, RuleInput, SplitPartInput, Transaction } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { t } from "@/i18n"
import { call, keys, sdk, updateTransactions, useDataMutation, type TransactionChange } from "@/lib/api"
import { categoryLabel } from "@/lib/categoryNames"
import { isSplit, rulePeers } from "@/lib/split"
import { keptSplitText, reachedText } from "./editFeedback"

/** Category and tag edits with instant feedback, Undo, and a one-click rule for the payee. */
export function useEditing(all: Transaction[], categories: Category[]) {
  const client = useQueryClient()
  const { notify, fail } = useFeedback()
  const ruleCreation = useDataMutation((body: RuleInput) => call(sdk.createRule({ body })))
  const nameOf = (id: number) => {
    const category = categories.find(item => item.id === id)
    return category ? categoryLabel(category) : ""
  }

  /** What the server edited ({ updated, skipped }), or null if it refused; callers announce success, Undo and rules only then. */
  async function run(change: TransactionChange) {
    // Optimistic: the table repaints before the server answers. A split booking keeps its parts, as on the server.
    client.setQueryData<Transaction[]>(keys.transactions, list => list?.map(tx => change.ids.includes(tx.id) ? {
      ...tx,
      ...(change.set_category && !isSplit(tx) ? { category_id: change.category_id ?? null, category_manual: change.category_id != null } : {}),
      ...(change.note !== undefined ? { note: change.note } : {}),
      tags: [...tx.tags.filter(tag => !change.remove_tags?.includes(tag)),
        ...(change.add_tags ?? []).filter(tag => !tx.tags.includes(tag))].sort(),
    } : tx))
    try {
      const result = await updateTransactions(change)
      return { updated: result.updated, skipped: result.skipped ?? 0 }
    } catch (error) {
      fail(error)
      return null
    } finally {
      await client.invalidateQueries()
    }
  }

  async function setCategory(ids: number[], categoryId: number | null) {
    const before = all.filter(tx => ids.includes(tx.id))
    const result = await run({ ids, set_category: true, category_id: categoryId })
    if (result === null) return
    const undo = {
      label: t("transactions.toast.undo"), run: async () => {
        // Bookings sorted by rules go back to the rules; manual ones get their old category back.
        const manual = new Map<number, number[]>()
        for (const tx of before) {
          if (tx.category_manual && tx.category_id != null) manual.set(tx.category_id, [...(manual.get(tx.category_id) ?? []), tx.id])
        }
        const automatic = before.filter(tx => !tx.category_manual || tx.category_id == null).map(tx => tx.id)
        if (automatic.length) await run({ ids: automatic, set_category: true, category_id: null })
        for (const [category, members] of manual) await run({ ids: members, set_category: true, category_id: category })
      },
    }
    const payees = new Set(before.map(tx => tx.counterparty).filter(Boolean))
    const [payee] = payees
    const others = payee && categoryId != null && payees.size === 1
      ? rulePeers(all, payee, ids, categoryId) : []
    // Split bookings the change left alone are named in a sentence of their own after the outcome.
    const withKept = (text: string) => [text, keptSplitText(result.skipped)].filter(Boolean).join(" ")
    if (others.length) {
      notify(withKept(t("transactions.toast.othersDiffer", { category: nameOf(categoryId!), n: others.length, payee })), undo, {
        label: t("transactions.toast.applyAsRule"), run: () => void createRule(payee, categoryId!),
      })
    } else {
      const reached = reachedText(ids, result.updated, result.skipped)
      notify(withKept(categoryId == null ? t("transactions.toast.cleared", { reached })
        : t("transactions.toast.set", { category: nameOf(categoryId), reached })), undo)
    }
  }

  async function createRule(payee: string, categoryId: number) {
    try {
      await ruleCreation.mutateAsync({ pattern: payee, field: "counterparty", match_type: "equals", category_id: categoryId })
      notify(t("transactions.toast.ruleCreated", { payee, category: nameOf(categoryId) }))
    } catch (error) {
      fail(error)
    }
  }

  async function addTag(ids: number[], tag: string) {
    const without = all.filter(tx => ids.includes(tx.id) && !tx.tags.includes(tag)).map(tx => tx.id)
    const result = await run({ ids, add_tags: [tag] })
    if (result === null) return
    notify(t("transactions.toast.tagged", { n: result.updated, tag }),
      { label: t("transactions.toast.undo"), run:() => void (without.length && run({ ids: without, remove_tags: [tag] })) })
  }

  async function removeTag(ids: number[], tag: string) {
    const had = all.filter(tx => ids.includes(tx.id) && tx.tags.includes(tag)).map(tx => tx.id)
    if (await run({ ids, remove_tags: [tag] }) === null) return
    notify(t("transactions.toast.untagged", { n: had.length, tag }),
      { label: t("transactions.toast.undo"), run:() => void (had.length && run({ ids: had, add_tags: [tag] })) })
  }

  const setNote = (id: number, note: string) => run({ ids: [id], note })

  /** Put `parts` in place of the booking's split, or remove it (null). True once the server took it. */
  async function writeSplit(id: number, parts: SplitPartInput[] | null) {
    try {
      await call(parts ? sdk.splitTransaction({ path: { transaction_id: id }, body: { parts } })
        : sdk.removeTransactionSplit({ path: { transaction_id: id } }))
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      await client.invalidateQueries()
    }
  }

  /** Undo for a split change: puts back the parts the booking has now (none for an unsplit one). Not offered
   * while a part's category is deleted, because the server takes no part without one. */
  function undoSplit(tx: Transaction) {
    const parts = tx.splits ?? []
    if (parts.some(part => part.category_id == null)) return []
    const before = isSplit(tx) ? parts.map(part => ({ category_id: part.category_id!, amount_cents: part.amount_cents })) : null
    return [{ label: t("transactions.toast.undo"), run: () => void writeSplit(tx.id, before) }]
  }

  async function setSplit(tx: Transaction, parts: SplitPartInput[]) {
    const undo = undoSplit(tx)
    if (!await writeSplit(tx.id, parts)) return false
    notify(t("transactions.toast.split", { n: new Set(parts.map(part => part.category_id)).size }), ...undo)
    return true
  }

  async function removeSplit(tx: Transaction) {
    const undo = undoSplit(tx)
    if (await writeSplit(tx.id, null)) notify(t("transactions.toast.splitRemoved"), ...undo)
  }

  return { setCategory, addTag, removeTag, setNote, createRule, setSplit, removeSplit }
}
