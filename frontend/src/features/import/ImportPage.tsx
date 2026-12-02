import { useRef, useState } from "react"
import { Link } from "@tanstack/react-router"
import { CheckCircle2, FileUp, ShieldCheck, Trash2, X } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, Empty, PageHead } from "@/components/ui"
import { call, sdk, useDataMutation, useImports } from "@/lib/api"
import { formatDate, plural } from "@/lib/format"
import { AccountsCard } from "./AccountsCard"
import { FilePreview, type PendingFile } from "./FilePreview"

type Pending = PendingFile

const requestBody = (file: Pending) => ({ file_name: file.name, content_base64: file.content, invert: file.invert ?? null,
  account_name: file.accountName?.trim() || null, account_kind: file.accountKind ?? null })

/** Bytes travel as base64 so the server can detect the file's encoding itself. */
async function toBase64(file: File) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let binary = ""
  // String.fromCharCode takes its bytes as arguments; 32 KiB stays below every engine's argument limit.
  for (let start = 0; start < bytes.length; start += 0x8000) binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000))
  return btoa(binary)
}

export function ImportPage() {
  const imports = useImports()
  const { confirm, fail, notify } = useFeedback()
  const [pending, setPending] = useState<Pending[]>([])
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  const commit = useDataMutation(async (files: Pending[]) => {
    const results = []
    for (const file of files) results.push(await call(sdk.createImport({ body: requestBody(file) })))
    return results
  })
  const remove = useDataMutation((id: number) => call(sdk.deleteImport({ path: { import_id: id } })))

  async function choose(files: FileList | null) {
    if (!files?.length) return
    setBusy(true)
    const next: Pending[] = []
    for (const file of [...files]) {
      next.push(await previewOf({ name: file.name, content: await toBase64(file) }))
    }
    setPending(next)
    setBusy(false)
  }

  async function previewOf(file: Pending): Promise<Pending> {
    try {
      return { ...file, error: undefined, preview: await call(sdk.previewImport({ body: requestBody(file) })) }
    } catch (error) {
      return { ...file, preview: undefined, error: error instanceof Error ? error.message : String(error) }
    }
  }

  async function change(index: number, update: Partial<Pending>, reload = false) {
    const next = { ...pending[index], ...update }
    setPending(list => list.map((item, position) => position === index ? next : item))
    // A sign flip changes amounts, so the counts and the sample are asked for again.
    if (reload) {
      const refreshed = await previewOf(next)
      setPending(list => list.map((item, position) => position === index ? refreshed : item))
    }
  }

  const ready = pending.filter(file => file.preview)
  const fresh = ready.reduce((sum, file) => sum + (file.preview?.rows_new ?? 0), 0)

  function importAll() {
    commit.mutate(ready, {
      onError: fail,
      onSuccess: results => {
        setPending([])
        notify(`Imported ${plural(results.reduce((sum, item) => sum + item.rows_new, 0), "new booking")}.`)
      },
    })
  }

  async function destroy(id: number, name: string, added: number) {
    const ok = await confirm({ title: `Remove “${name}”?`, confirm: "Remove bookings", danger: true,
      body: `This deletes the ${plural(added, "booking")} this file added, including your categories, tags and notes on them. The CSV file itself is not touched. This cannot be undone.` })
    if (ok) remove.mutate(id, { onError: fail, onSuccess: () => notify(`Removed ${name}.`) })
  }

  return <>
    <PageHead title="Import" subtitle="Add CSV exports from your bank. Overlapping time ranges are merged; nothing is counted twice."/>
    <label className={`dropzone ${over ? "over" : ""}`}
      onDragOver={event => { event.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
      onDrop={event => { event.preventDefault(); setOver(false); void choose(event.dataTransfer.files) }}>
      <FileUp size={34}/>
      <strong>{busy ? "Reading…" : "Drop CSV files here"}</strong>
      <span className="muted">or</span>
      <button type="button" className="btn primary" onClick={() => picker.current?.click()} disabled={busy}>Choose files</button>
      <input ref={picker} type="file" accept=".csv,.txt,text/csv" multiple hidden onChange={event => { void choose(event.target.files); event.target.value = "" }}/>
      <span className="row faint"><ShieldCheck size={14}/>Read on this computer only. The original file is never changed, uploaded or kept.</span>
    </label>

    {pending.length > 0 && <Card title="Check before importing" actions={<div className="row">
      <button type="button" className="btn" onClick={() => setPending([])}><X size={15}/>Cancel</button>
      <button type="button" className="btn primary" disabled={!ready.length || commit.isPending} onClick={importAll}>
        <CheckCircle2 size={15}/>{fresh ? `Import ${plural(fresh, "new booking")}` : "Nothing new – record files"}</button>
    </div>}>
      <div className="stack">{pending.map((file, index) =>
        <FilePreview key={file.name} file={file} change={(update, reload) => void change(index, update, reload)}/>)}</div>
    </Card>}

    <AccountsCard/>

    <Card title="Imported files" hint="Newest first">
      {imports.data?.length ? <table className="table">
        <thead><tr><th>File</th><th>Imported</th><th>Time range</th><th className="num">Rows</th><th className="num">Added</th><th/></tr></thead>
        <tbody>{imports.data.map(item => <tr key={item.id}>
          <td>{item.file_name}</td>
          <td className="muted">{formatDate(item.imported_at.slice(0, 10), "medium")} {item.imported_at.slice(11, 16)}</td>
          <td>{item.first_date && item.last_date ? `${formatDate(item.first_date)} – ${formatDate(item.last_date)}` : "–"}</td>
          <td className="num">{item.rows_total}</td><td className="num">{item.rows_new}</td>
          <td className="num"><button type="button" className="btn small icon ghost danger" aria-label={`Remove ${item.file_name}`}
            onClick={() => void destroy(item.id, item.file_name, item.rows_new)}><Trash2 size={15}/></button></td>
        </tr>)}</tbody>
      </table> : <Empty title="No files imported yet">Your bank's CSV export (Umsätze) is all you need.</Empty>}
      {Boolean(imports.data?.length) && <p className="muted" style={{ marginBottom: 0 }}><Link to="/">Go to the overview →</Link></p>}
    </Card>
  </>
}
