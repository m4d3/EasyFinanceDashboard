import { AlertTriangle, CreditCard, FileSpreadsheet, Landmark, Wallet } from "lucide-react"
import type { ImportPreview } from "@/api/generated"
import { type AccountKind, KIND_NAMES, formatDate, money, plural } from "@/lib/format"

export interface PendingFile {
  name: string
  content: string
  preview?: ImportPreview
  error?: string
  /** Owner's choices, sent with the preview and the import. */
  invert?: boolean
  accountName?: string
  accountKind?: AccountKind
}

export const KIND_ICONS = { checking: Landmark, savings: Landmark, credit_card: CreditCard, wallet: Wallet } as const

/** One file's check-before-import card: what was detected, how it will be stored, a sample. */
export function FilePreview({ file, change }: { file: PendingFile; change: (update: Partial<PendingFile>, reload?: boolean) => void }) {
  const preview = file.preview
  const single = preview?.accounts.length === 1 ? preview.accounts[0] : undefined
  return <div className="stack" style={{ gap: 8 }}>
    <strong className="row"><FileSpreadsheet size={16}/>{file.name}</strong>
    {file.error && <div className="notice error" role="alert">{file.error}</div>}
    {preview && <>
      <div className="stat-row">
        <div><strong>{preview.rows_new}</strong><span>new bookings</span></div>
        <div><strong>{preview.rows_duplicate}</strong><span>already imported</span></div>
        <div><strong>{formatDate(preview.first_date!, "medium")} – {formatDate(preview.last_date!, "medium")}</strong><span>time range</span></div>
        <div><strong>{preview.format}</strong><span>detected format</span></div>
      </div>
      <div className="row">
        {preview.accounts.map(account => {
          const Icon = KIND_ICONS[account.kind]
          return single ? <div key={account.key} className="row">
            <Icon size={16} className="muted"/>
            <label className="field">Account name
              <input className="input" maxLength={60} value={file.accountName ?? account.name}
                onChange={event => change({ accountName: event.target.value })}/></label>
            <label className="field">Kind
              <select className="select" value={file.accountKind ?? account.kind}
                onChange={event => change({ accountKind: event.target.value as AccountKind })}>
                {Object.entries(KIND_NAMES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></label>
            {account.known && <span className="badge">already imported before</span>}
          </div> : <span key={account.key} className="pill"><Icon size={13}/>{account.name} · {KIND_NAMES[account.kind]}</span>
        })}
      </div>
      {preview.invertible && <label className="check">
        <input type="checkbox" checked={preview.inverted} onChange={event => change({ invert: event.target.checked }, true)}/>
        This statement lists purchases as positive amounts (flip the card signs)
      </label>}
      {preview.pending > 0 && <div className="notice"><AlertTriangle size={14}/> {plural(preview.pending, "pending booking")} not imported.
        Banks change pending bookings when they book them; import a later export to get them.</div>}
      {preview.skipped.length > 0 && <div className="notice">{plural(preview.skipped.length, "line")} skipped: {preview.skipped.slice(0, 3).join("; ")}</div>}
      <table className="table">
        <thead><tr><th>Date</th><th>Payee</th><th>Purpose</th><th className="num">Amount</th><th/></tr></thead>
        <tbody>{preview.sample.map((row, index) => <tr key={index}>
          <td className="num">{formatDate(row.booking_date)}</td><td>{row.counterparty}</td>
          <td className="muted" style={{ maxWidth: 320, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.purpose}</td>
          <td className={`num ${row.amount_cents > 0 ? "positive" : ""}`}>{money(row.amount_cents, { sign: true, currency: row.currency })}</td>
          <td>{row.duplicate && <span className="badge">already there</span>}</td>
        </tr>)}</tbody>
      </table>
    </>}
  </div>
}
