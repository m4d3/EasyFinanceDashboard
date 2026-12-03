/** Monthly spending targets against what was spent. A target is a household figure: it compares with
 * the category's spending over all accounts, as `spendingByCategory` counts it (refunds lower it;
 * excluded categories and other currencies count zero). Amounts in cents. */
import type { SpendingTarget } from "@/api/generated"
import { type CategoryAmount, type Ledger, categoryOf } from "./stats"

export interface TargetRow {
  id: number; name: string; color: string
  actual: number; target: number
  /** The category's usual month, shown beside the target as a separate comparator. */
  usual: number
  /** Target minus actual: positive is left to spend, negative is over the target. */
  remaining: number
}

/** One row per target set for `month`, by category name. A target whose category is not in the
 * category list (deleted meanwhile, or a stale cache) is left out rather than shown nameless. */
export function targetRows(targets: SpendingTarget[], month: string, spending: CategoryAmount[],
  usual: Map<number, number>, ledger: Ledger): TargetRow[] {
  const spent = new Map(spending.map(item => [item.id, item.amount]))
  return targets.filter(item => item.month === month && ledger.categories.has(item.category_id)).map(item => {
    const category = categoryOf(item.category_id, ledger)
    const actual = spent.get(item.category_id) ?? 0
    return { id: item.category_id, name: category.name, color: category.color, actual, target: item.amount_cents,
      usual: usual.get(item.category_id) ?? 0, remaining: item.amount_cents - actual }
  }).sort((a, b) => a.name.localeCompare(b.name))
}

/** Euro cents from the amount field ("380", "380.5"); null for an empty, negative or unreadable entry. */
export function centsOf(input: string): number | null {
  if (!input.trim()) return null
  const euros = Number(input)
  return Number.isFinite(euros) && euros >= 0 ? Math.round(euros * 100) : null
}
