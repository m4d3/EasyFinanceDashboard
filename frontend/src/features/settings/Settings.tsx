import { useState } from "react"
import { AlertTriangle, Download, FolderOpen, ShieldCheck, Trash2 } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, PageHead, Segmented } from "@/components/ui"
import { type AppInfo, call, sdk, useDataMutation, useInfo } from "@/lib/api"
import { useFolderDialog } from "@/lib/desktop"
import { formatDate, plural } from "@/lib/format"
import { setThemeSetting, type ThemeSetting, useThemeSetting } from "@/lib/theme"

type FolderMode = "move" | "use"

/** Choose the data folder: move the database there, or use the one already there. */
function DataFolderForm({ info, close }: { info: AppInfo; close: () => void }) {
  const [folder, setFolder] = useState("")
  const browse = useFolderDialog()
  const { confirm, fail, notify } = useFeedback()
  const change = useDataMutation((body: { folder: string; mode: FolderMode }) => call(sdk.changeDataFolder({ body })))

  async function submit(mode: FolderMode) {
    const target = folder.trim()
    if (!target) return
    const ok = await confirm(mode === "move"
      ? { title: "Move the database?", confirm: "Move database",
          body: `The database moves from ${info.data_folder} to ${target}. The old file is deleted once the copy is checked and in use.` }
      : { title: "Use the database in that folder?", confirm: "Use that database",
          body: `The app switches to the database in ${target}. Your current database stays in ${info.data_folder}, unchanged.` })
    if (!ok) return
    change.mutate({ folder: target, mode }, { onError: fail, onSuccess: next => {
      notify(mode === "move" ? `Database moved to ${next.data_folder}.`
        : `Now using the database in ${next.data_folder}. The previous database stays in ${info.data_folder}.`)
      close()
    } })
  }

  return <form className="stack" onSubmit={event => { event.preventDefault(); void submit("move") }}>
    <div className="field"><label htmlFor="data-folder">New data folder</label>
      <div className="row">
        <input id="data-folder" className="input" style={{ flex: 1 }} required autoFocus maxLength={1000}
          placeholder="D:\Finance" value={folder} onChange={event => setFolder(event.target.value)}/>
        {browse && <button type="button" className="btn" onClick={() => void browse().then(path => path && setFolder(path), fail)}>Browse…</button>}
      </div>
    </div>
    <p className="muted" style={{ margin: 0 }}>A missing folder is created. A folder that already holds a database is never overwritten: use that database instead, and your current one stays where it is.</p>
    <div className="row">
      <button type="submit" className="btn primary" disabled={change.isPending}>Move database here…</button>
      <button type="button" className="btn" disabled={change.isPending} onClick={() => void submit("use")}>Use the database in that folder…</button>
      <button type="button" className="btn ghost" onClick={close}>Cancel</button>
    </div>
  </form>
}

export function Settings() {
  const info = useInfo()
  const theme = useThemeSetting()
  const { confirm, fail, notify } = useFeedback()
  const reset = useDataMutation(() => call(sdk.resetData()))
  const [choosing, setChoosing] = useState(false)

  async function wipe() {
    const ok = await confirm({ title: "Delete all data?", confirm: "Delete everything", danger: true,
      body: "All imported bookings, your categories, rules, tags and notes are deleted from this app. Starter categories and rules come back. Your CSV files are not touched. This cannot be undone." })
    if (ok) reset.mutate(undefined, { onError: fail, onSuccess: () => notify("All data deleted.") })
  }

  return <>
    <PageHead title="Settings"/>
    <div className="grid grid-2">
      <Card title="Appearance">
        <div className="field">Theme
          <Segmented label="Theme" value={theme} onChange={(value: ThemeSetting) => setThemeSetting(value)}
            options={[["system", "Like Windows"], ["light", "Light"], ["dark", "Dark"]] as const}/></div>
      </Card>
      <Card title="Your data">
        <div className="stack">
          {info.data?.data_folder_problem && <p className="notice row" role="alert" style={{ margin: 0 }}>
            <AlertTriangle size={15}/>{info.data.data_folder_problem}</p>}
          {info.data && <dl className="details">
            <dt>Bookings</dt><dd>{plural(info.data.transactions, "booking")}{info.data.first_date && ` · ${formatDate(info.data.first_date, "medium")} – ${formatDate(info.data.last_date!, "medium")}`}</dd>
            <dt>Data folder</dt><dd className="row"><code>{info.data.data_folder}</code>
              <button type="button" className="btn small" disabled={info.data.data_folder_fixed || choosing}
                onClick={() => setChoosing(true)}>Change folder…</button></dd>
            <dt>Database</dt><dd><code>{info.data.database_file}</code></dd>
            <dt>Version</dt><dd>{info.data.version}</dd>
          </dl>}
          {info.data?.data_folder_fixed && <p className="muted" style={{ margin: 0 }}>The environment variable <code>FINANCE_DASHBOARD_DATA</code> sets the data folder, so it cannot be changed here.</p>}
          {info.data && choosing && <DataFolderForm info={info.data} close={() => setChoosing(false)}/>}
          <p className="muted row" style={{ margin: 0 }}><FolderOpen size={15}/>To move the app, copy the exe together with its data folder. To back up, copy the data folder.</p>
          <div className="row">
            <a className="btn" href="/api/export" download><Download size={15}/>Export all bookings as CSV</a>
            <button type="button" className="btn danger" onClick={() => void wipe()}><Trash2 size={15}/>Delete all data…</button>
          </div>
        </div>
      </Card>
      <Card title="Privacy" className="span-2">
        <div className="stack muted">
          <p className="row" style={{ margin: 0 }}><ShieldCheck size={16} className="positive"/>Finance Dashboard works fully offline.</p>
          <ul style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 4 }}>
            <li>The app runs a local server on 127.0.0.1 only; other computers cannot reach it.</li>
            <li>The page may only talk to that local server: a Content-Security-Policy blocks every other address.</li>
            <li>Imported CSV files are read once and never changed, moved or kept. Bookings are stored in the data folder above.</li>
            <li>No accounts, no telemetry, no AI services, no internet connection needed.</li>
          </ul>
        </div>
      </Card>
    </div>
  </>
}
