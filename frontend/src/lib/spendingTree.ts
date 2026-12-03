/** The one dataset behind the spending treemap and its table: category groups, each with its
 * categories, every amount with its share of the period. Categories keep their ids, so two that
 * read alike (or Uncategorised) stay apart. Amounts in cents. */
import { type CategoryAmount, byGroup } from "./stats"

/** `share` is of the period's category spending, the sum of every leaf. */
export type TreeLeaf = CategoryAmount

export interface TreeGroup {
  group: string; amount: number; share: number
  /** The group's categories, largest first. */
  leaves: TreeLeaf[]
}

/** `spending` as `spendingByCategory` returns it; `total` is the sum of its leaves. */
export function spendingTree(spending: CategoryAmount[]) {
  const total = spending.reduce((sum, item) => sum + item.amount, 0)
  // Every amount is positive, so any leaf makes the total positive: no share divides by zero.
  const share = (amount: number) => amount / total
  const groups: TreeGroup[] = byGroup(spending).map(({ group, amount, categories }) => ({
    group, amount, share: share(amount),
    leaves: categories.map(item => ({ ...item, share: share(item.amount) })),
  }))
  return { total, groups }
}
