import { useQueryClient } from "@tanstack/react-query"
import type { Category, RuleInput, Transaction } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { call, keys, sdk, updateTransactions, useDataMutation, type TransactionChange } from "@/lib/api"
import { plural } from "@/lib/format"

/** Category and tag edits with instant feedback, Undo, and a one-click rule for the payee. */
export function useEditing(all: Transaction[], categories: Category[]) {
  const client = useQueryClient()
  const { notify, fail } = useFeedback()
  const ruleCreation = useDataMutation((body: RuleInput) => call(sdk.createRule({ body })))

  /** True once the server accepted the write; callers announce success, Undo and rules only then. */
  async function run(change: TransactionChange) {
    // Optimistic: the table repaints before the server answers.
    client.setQueryData<Transaction[]>(keys.transactions, list => list?.map(tx => change.ids.includes(tx.id) ? {
      ...tx,
      ...(change.set_category ? { category_id: change.category_id ?? null, category_manual: change.category_id != null } : {}),
      ...(change.note !== undefined ? { note: change.note } : {}),
      tags: [...tx.tags.filter(tag => !change.remove_tags?.includes(tag)),
        ...(change.add_tags ?? []).filter(tag => !tx.tags.includes(tag))].sort(),
    } : tx))
    try {
      await updateTransactions(change)
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      await client.invalidateQueries()
    }
  }

  async function setCategory(ids: number[], categoryId: number | null) {
    const before = all.filter(tx => ids.includes(tx.id))
    if (!await run({ ids, set_category: true, category_id: categoryId })) return
    const name = categoryId == null ? "Category cleared" : `${categories.find(item => item.id === categoryId)?.name} set`
    const undo = {
      label: "Undo", run: async () => {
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
      ? all.filter(tx => tx.counterparty === payee && !ids.includes(tx.id) && tx.category_id !== categoryId) : []
    if (others.length) {
      notify(`${name}. ${plural(others.length, "other booking")} from ${payee} differ.`, undo, {
        label: "Apply to all as rule", run: () => void createRule(payee, categoryId!),
      })
    } else {
      notify(`${name} for ${plural(ids.length, "booking")}.`, undo)
    }
  }

  async function createRule(payee: string, categoryId: number) {
    try {
      await ruleCreation.mutateAsync({ pattern: payee, field: "counterparty", match_type: "equals", category_id: categoryId })
      notify(`Rule created: everything from ${payee} goes to ${categories.find(item => item.id === categoryId)?.name}.`)
    } catch (error) {
      fail(error)
    }
  }

  async function addTag(ids: number[], tag: string) {
    const without = all.filter(tx => ids.includes(tx.id) && !tx.tags.includes(tag)).map(tx => tx.id)
    if (!await run({ ids, add_tags: [tag] })) return
    notify(`Tagged ${plural(ids.length, "booking")} “${tag}”.`,
      { label: "Undo", run: () => void (without.length && run({ ids: without, remove_tags: [tag] })) })
  }

  async function removeTag(ids: number[], tag: string) {
    const had = all.filter(tx => ids.includes(tx.id) && tx.tags.includes(tag)).map(tx => tx.id)
    if (!await run({ ids, remove_tags: [tag] })) return
    notify(`Removed “${tag}” from ${plural(had.length, "booking")}.`,
      { label: "Undo", run: () => void (had.length && run({ ids: had, add_tags: [tag] })) })
  }

  const setNote = (id: number, note: string) => run({ ids: [id], note })

  return { setCategory, addTag, removeTag, setNote, createRule }
}
