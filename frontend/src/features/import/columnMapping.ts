import type { ApiError, ColumnMapping, ImportLayout } from "@/api/generated"

/** The fields of a column assignment, in the order the form lists them (backend csv_mapping.FIELDS). */
export const MAPPED_FIELDS = ["booking_date", "amount", "debit", "credit", "counterparty", "purpose", "currency"] as const
export type MappedField = typeof MAPPED_FIELDS[number]

/** The error codes that mean "assign this file's columns": a layout no bank profile recognises, or an
 *  assignment that names a column the file no longer has. */
const ASKS_FOR_COLUMNS: ReadonlySet<unknown> = new Set(["header_missing", "mapping_stale"])

export const asksForColumns = (error: unknown) => ASKS_FOR_COLUMNS.has((error as Partial<ApiError> | undefined)?.code)

/** Whether the backend can read the file with `mapping`; until then no preview is asked for. */
export function isComplete({ columns }: ColumnMapping) {
  return Boolean(columns.booking_date && (columns.amount || (columns.debit && columns.credit)))
}

/** The assignment a file starts with: the one saved for its columns, else what their names give away. */
export function startingMapping(layout: ImportLayout): ColumnMapping {
  return layout.saved ?? { columns: { ...layout.suggested }, month_first: null, invert: false, currency: "EUR" }
}

/** `mapping` with `field` read from `column`; an empty `column` leaves the field unassigned. */
export function assign(mapping: ColumnMapping, field: MappedField, column: string): ColumnMapping {
  const { [field]: _dropped, ...columns } = mapping.columns
  return { ...mapping, columns: column ? { ...columns, [field]: column } : columns }
}

/** A three-letter currency code as the backend accepts it, or undefined while the owner is still typing one. */
export function currencyCode(text: string) {
  const code = text.trim().toUpperCase()
  return /^[A-Z]{3}$/.test(code) ? code : undefined
}
