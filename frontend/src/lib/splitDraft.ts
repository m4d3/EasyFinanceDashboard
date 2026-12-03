/** The split editor's arithmetic: what the owner typed for each part as signed cents, and what is still
 * left to allocate. Pure, so the drawer only renders it. Amounts in integer cents. */
import type { SplitPartInput, Transaction } from "@/api/generated"
import { locale } from "./language"
import { partsOf } from "./split"
import { parseEuroInput } from "./statementCheck"

/** One row of the editor: a category (null until chosen) and the amount as typed. */
export interface DraftPart { category_id: number | null; text: string }

/** Why the parts cannot be saved yet; null when they can. */
export type DraftProblem = "few" | "unreadable" | "category" | "unbalanced"

export interface DraftCheck {
  /** Still to allocate, in the booking's direction: positive is missing, negative is too much. */
  left: number
  problem: DraftProblem | null
  /** The parts to save, once `problem` is null. */
  parts: SplitPartInput[] | null
}

/** Typed text as a part's signed cents. The owner types in the booking's direction, so "65" of a -90.00
 * debit is -65.00, and a minus sign is money the other way (a deposit back on the same receipt). Null for
 * empty, unreadable or zero text. */
export function partCents(text: string, bookingCents: number): number | null {
  const typed = parseEuroInput(text)
  if (typed === null || typed === 0) return null
  return bookingCents < 0 ? -typed : typed
}

/** The most parts one booking takes: the server's limit (backend/app/models.py, SplitInput). */
export const MAX_PARTS = 20

/** Cents in the booking's direction as the editor shows them: the language's decimal mark without
 * grouping ("65,00"), so `partCents` reads them back unchanged. */
export function typedText(typed: number) {
  return new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: false })
    .format(typed / 100)
}

/** A part's signed cents as the editor shows them (`typedText`). */
export const partText = (cents: number, bookingCents: number) => typedText(bookingCents < 0 ? -cents : cents)

/** The rows the editor opens with: a split booking's parts; else the whole amount in the booking's own
 * category and an empty second row to split it into. */
export function startDraft(tx: Transaction): DraftPart[] {
  const rows = partsOf(tx).map(part => ({ category_id: part.category_id, text: partText(part.amount_cents, tx.amount_cents) }))
  return rows.length > 1 ? rows : [...rows, { category_id: null, text: "" }]
}

/** Whether the rows make a split of `bookingCents`, the server's own rule: two parts or more, each with a
 * category and an amount, adding up exactly to the booking. */
export function checkDraft(draft: DraftPart[], bookingCents: number): DraftCheck {
  const cents = draft.map(part => partCents(part.text, bookingCents))
  const allocated = cents.reduce<number>((sum, value) => sum + (value ?? 0), 0)
  const left = bookingCents < 0 ? allocated - bookingCents : bookingCents - allocated
  const problem: DraftProblem | null = draft.length < 2 ? "few"
    : cents.includes(null) ? "unreadable"
    : draft.some(part => part.category_id == null) ? "category"
    : left !== 0 ? "unbalanced" : null
  const parts = problem ? null : draft.map((part, index) => ({ category_id: part.category_id!, amount_cents: cents[index]! }))
  return { left, problem, parts }
}
