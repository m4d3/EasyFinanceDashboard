import { useRef, useState } from "react"
import { Link } from "@tanstack/react-router"
import { CheckCircle2, FileUp, ShieldCheck, Trash2, X } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, Empty, PageHead } from "@/components/ui"
import { call, sdk, useDataMutation, useImports } from "@/lib/api"
import { useT } from "@/i18n"
import { formatDate } from "@/lib/format"
import { AccountsCard } from "./AccountsCard"
import type { ColumnMapping } from "@/api/generated"
import { asksForColumns, isComplete, startingMapping } from "./columnMapping"
import { FilePreview, type PendingFile } from "./FilePreview"
import { applyPreview, edit, loadFiles, remap, type Pending } from "./pendingFiles"

const requestBody = (file: PendingFile) => ({ file_name: file.name, content_base64: file.content, invert: file.invert ?? null,
  account_name: file.accountName?.trim() || null, account_kind: file.accountKind ?? null, mapping: file.mapping ?? null })

/** How many bookings importing `files` adds. Each preview compares its file with the stored data
 * only, so a new booking two files hold appears in both; the union counts it once, as the import does. */
export const batchNewCount = (files: readonly PendingFile[]) =>
  new Set(files.flatMap(file => file.preview?.new_fingerprints ?? [])).size

/** Bytes travel as base64 so the server can detect the file's encoding itself. */
async function toBase64(file: File) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let binary = ""
  // String.fromCharCode takes its bytes as arguments; 32 KiB stays below every engine's argument limit.
  for (let start = 0; start < bytes.length; start += 0x8000) binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000))
  return btoa(binary)
}

export function ImportPage() {
  const t = useT()
  const imports = useImports()
  const { confirm, fail, notify } = useFeedback()
  const [pending, setPending] = useState<Pending[]>([])
  // The newest list, readable from an async continuation that closed over an older render.
  const latest = useRef<Pending[]>([])
  const store = (list: Pending[]) => { latest.current = list; setPending(list) }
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
    try {
      store(await loadFiles([...files].map(file => ({ name: file.name, read: () => toBase64(file) })), previewOf))
    } finally {
      setBusy(false)
    }
  }

  async function previewOf<T extends PendingFile>(file: T): Promise<T> {
    try {
      const answer = await sdk.previewImport({ body: requestBody(file) })
      if (!file.layout && asksForColumns(answer.error)) return await assignColumns(file)
      return { ...file, error: undefined, preview: await call(Promise.resolve(answer)) }
    } catch (error) {
      return { ...file, preview: undefined, error: error instanceof Error ? error.message : String(error) }
    }
  }

  /** A file whose layout the importer did not recognise: list its columns for the owner to assign, and
   *  preview it at once when the assignment saved for these columns (or their names) already suffices. */
  async function assignColumns<T extends PendingFile>(file: T): Promise<T> {
    const layout = await call(sdk.readImportLayout({ body: requestBody(file) }))
    const mapping = startingMapping(layout)
    const assigned = { ...file, layout, mapping, preview: undefined, error: undefined }
    return isComplete(mapping) ? previewOf(assigned) : assigned
  }

  async function change(id: number, update: Partial<PendingFile>, reload = false) {
    store(edit(latest.current, id, update, reload))
    // A sign flip changes amounts, so the counts and the sample are asked for again.
    if (reload) await refresh(id)
  }

  async function remapFile(id: number, mapping: ColumnMapping) {
    const complete = isComplete(mapping)
    store(remap(latest.current, id, mapping, complete))
    if (complete) await refresh(id)
  }

  /** Asks for the preview of the file's current choices. Responses can arrive in any order and the
   *  owner keeps editing meanwhile: only the answer to this file's newest request is merged, and only
   *  its preview fields. */
  async function refresh(id: number) {
    const file = latest.current.find(item => item.id === id)
    if (!file) return
    const refreshed = await previewOf(file)
    store(applyPreview(latest.current, id, file.request, refreshed))
  }

  const ready = pending.filter(file => file.preview)
  const fresh = batchNewCount(ready)

  function importAll() {
    commit.mutate(ready, {
      onError: fail,
      onSuccess: results => {
        store([])
        notify(t("import.done", { n: results.reduce((sum, item) => sum + item.rows_new, 0) }))
      },
    })
  }

  async function destroy(id: number, name: string, added: number) {
    const ok = await confirm({ title: t("import.remove.title", { name }), confirm: t("import.remove.confirm"), danger: true,
      body: t("import.remove.body", { n: added }) })
    if (ok) remove.mutate(id, { onError: fail, onSuccess: () => notify(t("import.remove.done", { name })) })
  }

  return <>
    <PageHead title={t("import.title")} subtitle={t("import.subtitle")}/>
    <label className={`dropzone ${over ? "over" : ""}`}
      onDragOver={event => { event.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
      onDrop={event => { event.preventDefault(); setOver(false); void choose(event.dataTransfer.files) }}>
      <FileUp size={34}/>
      <strong>{busy ? t("import.reading") : t("import.drop")}</strong>
      <span className="muted">{t("import.or")}</span>
      <button type="button" className="btn primary" onClick={() => picker.current?.click()} disabled={busy}>{t("import.choose")}</button>
      <input ref={picker} type="file" accept=".csv,.txt,text/csv,.xml,application/xml,text/xml" multiple hidden onChange={event => { void choose(event.target.files); event.target.value = "" }}/>
      <span className="row faint"><ShieldCheck size={14}/>{t("import.privacy")}</span>
    </label>

    {pending.length > 0 && <Card title={t("import.check.title")} actions={<div className="row">
      <button type="button" className="btn" onClick={() => store([])}><X size={15}/>{t("import.cancel")}</button>
      <button type="button" className="btn primary" disabled={!ready.length || commit.isPending || pending.some(file => file.checking)} onClick={importAll}>
        <CheckCircle2 size={15}/>{fresh ? t("import.run", { n: fresh }) : t("import.runNothingNew")}</button>
    </div>}>
      <div className="stack">{pending.map(file =>
        <FilePreview key={file.id} file={file} change={(update, reload) => void change(file.id, update, reload)}
          remap={mapping => void remapFile(file.id, mapping)}/>)}</div>
    </Card>}

    <AccountsCard/>

    <Card title={t("import.files.title")} hint={t("import.files.hint")}>
      {imports.data?.length ? <table className="table">
        <thead><tr><th>{t("import.files.file")}</th><th>{t("import.files.imported")}</th><th>{t("import.files.range")}</th><th className="num">{t("import.files.rows")}</th><th className="num">{t("import.files.added")}</th><th/></tr></thead>
        <tbody>{imports.data.map(item => <tr key={item.id}>
          <td>{item.file_name}</td>
          <td className="muted">{formatDate(item.imported_at.slice(0, 10), "medium")} {item.imported_at.slice(11, 16)}</td>
          <td>{item.first_date && item.last_date ? `${formatDate(item.first_date)} – ${formatDate(item.last_date)}` : "–"}</td>
          <td className="num">{item.rows_total}</td><td className="num">{item.rows_new}</td>
          <td className="num"><button type="button" className="btn small icon ghost danger" aria-label={t("import.remove.label", { name: item.file_name })}
            onClick={() => void destroy(item.id, item.file_name, item.rows_new)}><Trash2 size={15}/></button></td>
        </tr>)}</tbody>
      </table> : <Empty title={t("import.files.empty")}>{t("import.files.emptyHint")}</Empty>}
      {Boolean(imports.data?.length) && <p className="muted" style={{ marginBottom: 0 }}><Link to="/">{t("import.files.overview")}</Link></p>}
    </Card>
  </>
}
