/** Split bookings: one booking's money allocated to several categories (backend `Store.set_split`).
 * Category figures count the parts; balances, recurring payments, the booking list and its search keep the
 * booking whole, so an account still moves by the booking's full amount once. Amounts in integer cents. */
import type { SplitPart, Transaction } from "@/api/generated"

export const isSplit = (tx: Transaction) => (tx.splits?.length ?? 0) > 0

/** Whether any category the booking counts under passes `test`: a split booking's parts' categories, else
 * its own. Allocates nothing, for filters and counts that run over every booking. */
export const anyCategory = (tx: Transaction, test: (id: number | null) => boolean) =>
  isSplit(tx) ? tx.splits!.some(part => test(part.category_id)) : test(tx.category_id)

/** Whether the booking still waits for a category, by the categories it counts under: a split booking is open
 * only through a part with none (a deleted category leaves its part null), never through its own category.
 * One definition for the sidebar badge, the overview insight and the Uncategorised filter, so count and list agree. */
export const isUncategorised = (tx: Transaction) => anyCategory(tx, id => id == null)

/** The other bookings of `payee` a new rule for `categoryId` would still re-sort: not the edited `ids`, not already
 * in that category, and never a split booking, since a rule cannot change what a split counts under. */
export const rulePeers = (all: Transaction[], payee: string, ids: number[], categoryId: number) =>
  all.filter(tx => tx.counterparty === payee && !ids.includes(tx.id) && !isSplit(tx) && tx.category_id !== categoryId)

/** The parts a booking counts under: its split, or its whole amount under its own category. */
export function partsOf(tx: Transaction): SplitPart[] {
  return isSplit(tx) ? tx.splits! : [{ category_id: tx.category_id, amount_cents: tx.amount_cents }]
}

/** The bookings as category figures sum them: a split booking becomes one booking-shaped piece per
 * category it names, carrying that category and the sum of its parts there; every other booking stays
 * itself. A piece keeps the booking's id, date, payee and currency, so date, payee and currency figures
 * read it like the booking, and one category counts the booking once. Without a split booking the input
 * list itself comes back: no copy on the common path. */
export function categoryPieces(txs: Transaction[]): Transaction[] {
  if (!txs.some(isSplit)) return txs
  const pieces: Transaction[] = []
  for (const tx of txs) {
    if (!isSplit(tx)) {
      pieces.push(tx)
      continue
    }
    const perCategory = new Map<number | null, number>()
    for (const part of tx.splits!) perCategory.set(part.category_id, (perCategory.get(part.category_id) ?? 0) + part.amount_cents)
    for (const [category_id, amount_cents] of perCategory) pieces.push({ ...tx, category_id, amount_cents, splits: [] })
  }
  return pieces
}
