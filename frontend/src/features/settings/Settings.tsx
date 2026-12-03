import { useState } from "react"
import { AlertTriangle, Download, FolderOpen, ShieldCheck, Trash2 } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, PageHead, Segmented } from "@/components/ui"
import { useT } from "@/i18n"
import { type AppInfo, call, sdk, useDataMutation, useInfo } from "@/lib/api"
import { useFolderDialog } from "@/lib/desktop"
import { formatDate } from "@/lib/format"
import { LANGUAGE_NAMES, type LanguageSetting, setLanguageSetting, useLanguageSetting } from "@/lib/language"
import { messageText } from "@/lib/messages"
import { setThemeSetting, type ThemeSetting, useThemeSetting } from "@/lib/theme"

type FolderMode = "move" | "use"

/** Choose the data folder: move the database there, or use the one already there. */
function DataFolderForm({ info, close }: { info: AppInfo; close: () => void }) {
  const t = useT()
  const [folder, setFolder] = useState("")
  const browse = useFolderDialog()
  const { confirm, fail, notify } = useFeedback()
  const change = useDataMutation((body: { folder: string; mode: FolderMode }) => call(sdk.changeDataFolder({ body })))

  async function submit(mode: FolderMode) {
    const target = folder.trim()
    if (!target) return
    const from = info.data_folder
    const ok = await confirm(mode === "move"
      ? { title: t("settings.move.title"), confirm: t("settings.move.confirm"), body: t("settings.move.body", { from, to: target }) }
      : { title: t("settings.use.title"), confirm: t("settings.use.confirm"), body: t("settings.use.body", { from, to: target }) })
    if (!ok) return
    change.mutate({ folder: target, mode }, { onError: fail, onSuccess: next => {
      notify(mode === "move" ? t("settings.move.done", { folder: next.data_folder })
        : t("settings.use.done", { folder: next.data_folder, from }))
      close()
    } })
  }

  return <form className="stack" onSubmit={event => { event.preventDefault(); void submit("move") }}>
    <div className="field"><label htmlFor="data-folder">{t("settings.form.folder")}</label>
      <div className="row">
        <input id="data-folder" className="input" style={{ flex: 1 }} required autoFocus maxLength={1000}
          // ui-text-ignore: a sample Windows path, not language
          placeholder="D:\Finance" value={folder} onChange={event => setFolder(event.target.value)}/>
        {browse && <button type="button" className="btn" onClick={() => void browse().then(path => path && setFolder(path), fail)}>{t("settings.form.browse")}</button>}
      </div>
    </div>
    <p className="muted" style={{ margin: 0 }}>{t("settings.form.hint")}</p>
    <div className="row">
      <button type="submit" className="btn primary" disabled={change.isPending}>{t("settings.form.move")}</button>
      <button type="button" className="btn" disabled={change.isPending} onClick={() => void submit("use")}>{t("settings.form.use")}</button>
      <button type="button" className="btn ghost" onClick={close}>{t("settings.form.cancel")}</button>
    </div>
  </form>
}

export function Settings() {
  const info = useInfo()
  const theme = useThemeSetting()
  const languageSetting = useLanguageSetting()
  const t = useT()
  const { confirm, fail, notify } = useFeedback()
  const reset = useDataMutation(() => call(sdk.resetData()))
  const [choosing, setChoosing] = useState(false)

  async function wipe() {
    const ok = await confirm({ title: t("settings.wipe.title"), confirm: t("settings.wipe.confirm"), danger: true,
      body: t("settings.wipe.body") })
    if (ok) reset.mutate(undefined, { onError: fail, onSuccess: () => notify(t("settings.wipe.done")) })
  }

  return <>
    <PageHead title={t("settings.title")}/>
    <div className="grid grid-2">
      <Card title={t("settings.appearance")}>
        <div className="stack">
          <div className="field">{t("settings.theme")}
            <Segmented label={t("settings.theme")} value={theme} onChange={(value: ThemeSetting) => setThemeSetting(value)}
              options={[["system", t("settings.theme.system")], ["light", t("settings.theme.light")], ["dark", t("settings.theme.dark")]] as const}/></div>
          <div className="field">{t("language.label")}
            <Segmented label={t("language.label")} value={languageSetting} onChange={(value: LanguageSetting) => setLanguageSetting(value)}
              options={[["system", t("language.system")], ["en", LANGUAGE_NAMES.en], ["de", LANGUAGE_NAMES.de]] as const}/></div>
        </div>
      </Card>
      <Card title={t("settings.data")}>
        <div className="stack">
          {info.data?.data_folder_problem && <p className="notice row" role="alert" style={{ margin: 0 }}>
            <AlertTriangle size={15}/>{messageText(info.data.data_folder_problem_code, info.data.data_folder_problem_params, info.data.data_folder_problem)}</p>}
          {info.data && <dl className="details">
            <dt>{t("settings.bookings")}</dt><dd>{t("settings.bookingCount", { n: info.data.transactions })}{info.data.first_date && ` · ${formatDate(info.data.first_date, "medium")} – ${formatDate(info.data.last_date!, "medium")}`}</dd>
            <dt>{t("settings.dataFolder")}</dt><dd className="row"><code>{info.data.data_folder}</code>
              <button type="button" className="btn small" disabled={info.data.data_folder_fixed || choosing}
                onClick={() => setChoosing(true)}>{t("settings.changeFolder")}</button></dd>
            <dt>{t("settings.database")}</dt><dd><code>{info.data.database_file}</code></dd>
            <dt>{t("settings.version")}</dt><dd>{info.data.version}</dd>
          </dl>}
          {/* ui-text-ignore: an environment variable name, not language */}
          {info.data?.data_folder_fixed && <p className="muted" style={{ margin: 0 }}>{t("settings.folderFixed.before")} <code>FINANCE_DASHBOARD_DATA</code> {t("settings.folderFixed.after")}</p>}
          {info.data && choosing && <DataFolderForm info={info.data} close={() => setChoosing(false)}/>}
          <p className="muted row" style={{ margin: 0 }}><FolderOpen size={15}/>{t("settings.backupHint")}</p>
          <div className="row">
            <a className="btn" href="/api/export" download><Download size={15}/>{t("settings.export")}</a>
            <button type="button" className="btn danger" onClick={() => void wipe()}><Trash2 size={15}/>{t("settings.wipe")}</button>
          </div>
        </div>
      </Card>
      <Card title={t("settings.privacy")} className="span-2">
        <div className="stack muted">
          <p className="row" style={{ margin: 0 }}><ShieldCheck size={16} className="positive"/>{t("settings.privacy.offline")}</p>
          <ul style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 4 }}>
            <li>{t("settings.privacy.local")}</li>
            <li>{t("settings.privacy.csp")}</li>
            <li>{t("settings.privacy.files")}</li>
            <li>{t("settings.privacy.none")}</li>
          </ul>
        </div>
      </Card>
    </div>
  </>
}
