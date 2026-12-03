import { AlertTriangle, CreditCard, FileSpreadsheet, Landmark, Wallet } from "lucide-react"
import type { ColumnMapping, ImportLayout, ImportPreview } from "@/api/generated"
import { t, useT } from "@/i18n"
import { type AccountKind, KIND_NAMES, formatDate, money } from "@/lib/format"
import { messageText } from "@/lib/messages"
import { ColumnMappingForm } from "./ColumnMappingForm"

export interface PendingFile {
  name: string
  content: string
  preview?: ImportPreview
  error?: string
  /** Owner's choices, sent with the preview and the import. */
  invert?: boolean
  accountName?: string
  accountKind?: AccountKind
  /** A layout no bank profile recognises: its columns, and the owner's assignment of them. */
  layout?: ImportLayout
  mapping?: ColumnMapping
}

export const KIND_ICONS = { checking: Landmark, savings: Landmark, credit_card: CreditCard, wallet: Wallet } as const

const EXAMPLES = 3

/** "100 lines skipped: …" with the first examples; empty when no line was rejected. The preview
 * carries only a few examples, so the count comes from skipped_count, never from their number.
 * Each example reads in the current language from its code; `skipped` holds the same lines in
 * English, in the same order, for a code the catalog lacks or a backend that sends no codes. */
export function skippedSummary({ skipped, skipped_details = [], skipped_count }:
  Pick<ImportPreview, "skipped" | "skipped_count"> & Partial<Pick<ImportPreview, "skipped_details">>) {
  if (!skipped_count) return ""
  const examples = skipped.slice(0, EXAMPLES).map((english, index) => {
    const detail = skipped_details[index]
    const reason = detail && messageText(detail.code, detail.params, "")
    // The line number as the file shows it in an editor: no digit grouping.
    return reason ? t("import.preview.skippedLine", { line: String(detail.line), reason }) : english
  })
  return t("import.preview.skipped", { n: skipped_count, examples: examples.join("; ") })
}

/** One file's check-before-import card: what was detected, how it will be stored, a sample. */
export function FilePreview({ file, change, remap }: { file: PendingFile; change: (update: Partial<PendingFile>, reload?: boolean) => void
  remap: (mapping: ColumnMapping) => void }) {
  const t = useT()
  const preview = file.preview
  const single = preview?.accounts.length === 1 ? preview.accounts[0] : undefined
  return <div className="stack" style={{ gap: 8 }}>
    <strong className="row"><FileSpreadsheet size={16}/>{file.name}</strong>
    {file.error && <div className="notice error" role="alert">{file.error}</div>}
    {file.layout && file.mapping && <ColumnMappingForm layout={file.layout} mapping={file.mapping}
      notes={preview?.mapping_notes ?? []} remap={remap}/>}
    {preview && <>
      <div className="stat-row">
        <div><strong>{preview.rows_new}</strong><span>{t("import.preview.new")}</span></div>
        <div><strong>{preview.rows_duplicate}</strong><span>{t("import.preview.duplicate")}</span></div>
        <div><strong>{formatDate(preview.first_date!, "medium")} – {formatDate(preview.last_date!, "medium")}</strong><span>{t("import.preview.range")}</span></div>
        <div><strong>{preview.format}</strong><span>{t("import.preview.format")}</span></div>
      </div>
      <div className="row">
        {preview.accounts.map(account => {
          const Icon = KIND_ICONS[account.kind]
          return single ? <div key={account.key} className="row">
            <Icon size={16} className="muted"/>
            <label className="field">{t("import.preview.accountName")}
              <input className="input" maxLength={60} value={file.accountName ?? account.name}
                onChange={event => change({ accountName: event.target.value })}/></label>
            <label className="field">{t("import.preview.kind")}
              <select className="select" value={file.accountKind ?? account.kind}
                onChange={event => change({ accountKind: event.target.value as AccountKind })}>
                {Object.entries(KIND_NAMES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></label>
            {account.known && <span className="badge">{t("import.preview.known")}</span>}
          </div> : <span key={account.key} className="pill"><Icon size={13}/>{account.name} · {KIND_NAMES[account.kind]}</span>
        })}
      </div>
      {preview.invertible && <label className="check">
        <input type="checkbox" checked={preview.inverted} onChange={event => change({ invert: event.target.checked }, true)}/>
        {t("import.preview.invert")}
      </label>}
      {preview.pending > 0 && <div className="notice"><AlertTriangle size={14}/> {t("import.preview.pending", { n: preview.pending })}</div>}
      {preview.skipped_count > 0 && <div className="notice">{skippedSummary(preview)}</div>}
      <table className="table">
        <thead><tr><th>{t("import.preview.date")}</th><th>{t("import.preview.payee")}</th><th>{t("import.preview.purpose")}</th><th className="num">{t("import.preview.amount")}</th><th/></tr></thead>
        <tbody>{preview.sample.map((row, index) => <tr key={index}>
          <td className="num">{formatDate(row.booking_date)}</td><td>{row.counterparty}</td>
          <td className="muted" style={{ maxWidth: 320, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.purpose}</td>
          <td className={`num ${row.amount_cents > 0 ? "positive" : ""}`}>{money(row.amount_cents, { sign: true, currency: row.currency })}</td>
          <td>{row.duplicate && <span className="badge">{t("import.preview.already")}</span>}</td>
        </tr>)}</tbody>
      </table>
    </>}
  </div>
}
