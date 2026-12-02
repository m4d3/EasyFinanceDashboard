/** Builders for unit tests: a booking and a category with every field the API sends, defaults filled in. */
import type { Category, Transaction } from "@/api/generated"

let nextId = 1

export function booking(fields: Partial<Transaction> & Pick<Transaction, "booking_date" | "amount_cents">): Transaction {
  return {
    id: nextId++, import_id: 1, account_iban: "DE02120300000000202051", account_name: "Giro",
    value_date: fields.booking_date, counterparty: "", counterparty_iban: "", counterparty_bic: "", booking_text: "",
    purpose: "", currency: "EUR", balance_cents: null, bank_note: "", creditor_id: "", mandate_ref: "",
    category_id: null, category_manual: false, note: "", tags: [], ...fields,
  }
}

export function category(id: number, name: string, fields: Partial<Category> = {}): Category {
  return { id, name, group: "Other", color: "#8a8f98", excluded: false, transaction_count: 0, ...fields }
}
