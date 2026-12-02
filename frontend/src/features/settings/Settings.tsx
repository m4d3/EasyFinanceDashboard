import { Download, FolderOpen, ShieldCheck, Trash2 } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, PageHead, Segmented } from "@/components/ui"
import { call, sdk, useDataMutation, useInfo } from "@/lib/api"
import { formatDate, plural } from "@/lib/format"
import { setThemeSetting, type ThemeSetting, useThemeSetting } from "@/lib/theme"

export function Settings() {
  const info = useInfo()
  const theme = useThemeSetting()
  const { confirm, fail, notify } = useFeedback()
  const reset = useDataMutation(() => call(sdk.resetData()))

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
          {info.data && <dl className="details">
            <dt>Bookings</dt><dd>{plural(info.data.transactions, "booking")}{info.data.first_date && ` · ${formatDate(info.data.first_date, "medium")} – ${formatDate(info.data.last_date!, "medium")}`}</dd>
            <dt>Data folder</dt><dd><code>{info.data.data_folder}</code></dd>
            <dt>Database</dt><dd><code>{info.data.database_file}</code></dd>
            <dt>Version</dt><dd>{info.data.version}</dd>
          </dl>}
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
