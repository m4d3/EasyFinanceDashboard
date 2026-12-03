import { useState } from "react"
import { AlertTriangle, Columns3 } from "lucide-react"
import type { ColumnMapping, ImportLayout, ImportPreview } from "@/api/generated"
import { useT } from "@/i18n"
import { MAPPED_FIELDS, assign, currencyCode, isComplete } from "./columnMapping"

type DateOrder = "auto" | "day" | "month"

const orderOf = (mapping: ColumnMapping): DateOrder =>
  mapping.month_first == null ? "auto" : mapping.month_first ? "month" : "day"
const MONTH_FIRST: Record<DateOrder, boolean | null> = { auto: null, day: false, month: true }

/** The owner's assignment of a file's columns, for a layout the importer did not recognise. Every
 *  change asks for a new preview at once, so the sample below shows what the assignment reads. */
export function ColumnMappingForm({ layout, mapping, notes, remap }: { layout: ImportLayout; mapping: ColumnMapping
  notes: NonNullable<ImportPreview["mapping_notes"]>; remap: (mapping: ColumnMapping) => void }) {
  const t = useT()
  const currency = mapping.currency ?? "EUR"
  // What the owner types; sent once it is a three-letter code, so "U" on the way to "USD" asks for nothing.
  const [currencyText, setCurrencyText] = useState(currency)
  return <fieldset className="stack" style={{ gap: 8, border: 0, padding: 0, margin: 0 }}>
    <legend className="row"><Columns3 size={16}/><strong>{t("import.mapping.title")}</strong></legend>
    <p className="muted" style={{ margin: 0 }}>{layout.saved ? t("import.mapping.saved") : t("import.mapping.hint")}</p>
    <div className="row" style={{ alignItems: "end" }}>
      {MAPPED_FIELDS.map(field => <label key={field} className="field">{t(`import.mapping.field.${field}`)}
        <select className="select" value={mapping.columns[field] ?? ""} onChange={event => remap(assign(mapping, field, event.target.value))}>
          <option value="">{t("import.mapping.none")}</option>
          {layout.columns.map(column => <option key={column.name} value={column.name}>
            {column.examples[0] ? `${column.name} (${column.examples[0]})` : column.name}</option>)}
        </select></label>)}
    </div>
    <div className="row" style={{ alignItems: "end" }}>
      <label className="field">{t("import.mapping.dateOrder")}
        <select className="select" value={orderOf(mapping)}
          onChange={event => remap({ ...mapping, month_first: MONTH_FIRST[event.target.value as DateOrder] })}>
          {(["auto", "day", "month"] as const).map(order => <option key={order} value={order}>{t(`import.mapping.dateOrder.${order}`)}</option>)}
        </select></label>
      {!mapping.columns.currency && <label className="field">{t("import.mapping.currency")}
        <input className="input" maxLength={3} size={5} value={currencyText} aria-invalid={!currencyCode(currencyText)}
          onChange={event => {
            setCurrencyText(event.target.value)
            const code = currencyCode(event.target.value)
            if (code && code !== currency) remap({ ...mapping, currency: code })
          }}/></label>}
      <label className="check">
        <input type="checkbox" checked={mapping.invert ?? false} onChange={event => remap({ ...mapping, invert: event.target.checked })}/>
        {t("import.mapping.invert")}
      </label>
    </div>
    {!isComplete(mapping) && <div className="notice">{t("import.mapping.incomplete")}</div>}
    {notes.map(note => <div key={note} className="notice"><AlertTriangle size={14}/> {t(`import.mapping.note.${note}`, { currency })}</div>)}
  </fieldset>
}
