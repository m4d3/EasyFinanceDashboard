import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react"
import { X } from "lucide-react"
import { useT } from "@/i18n"

interface Action { label: string; run: () => void }
interface Toast { id: number; text: string; error?: boolean; actions?: Action[] }
interface Feedback {
  notify: (text: string, ...actions: Action[]) => void
  fail: (error: unknown) => void
  confirm: (options: ConfirmOptions) => Promise<boolean>
}
interface ConfirmOptions { title: string; body: ReactNode; confirm: string; danger?: boolean }

const FeedbackContext = createContext<Feedback | null>(null)
// Long enough to read a sentence and reach the Undo button; errors stay until closed.
const TOAST_MS = 7000

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const t = useT()
  const [toasts, setToasts] = useState<Toast[]>([])
  const [dialog, setDialog] = useState<(ConfirmOptions & { resolve: (ok: boolean) => void }) | null>(null)
  const sequence = useRef(0)

  const dismiss = useCallback((id: number) => setToasts(list => list.filter(toast => toast.id !== id)), [])
  const push = useCallback((toast: Omit<Toast, "id">) => {
    const id = ++sequence.current
    setToasts(list => [...list.slice(-2), { ...toast, id }])
    if (!toast.error) setTimeout(() => dismiss(id), TOAST_MS)
  }, [dismiss])

  const value: Feedback = {
    notify: useCallback((text, ...actions) => push({ text, actions }), [push]),
    fail: useCallback(error => push({ text: error instanceof Error ? error.message : String(error), error: true }), [push]),
    confirm: useCallback(options => new Promise<boolean>(resolve => setDialog({ ...options, resolve })), []),
  }

  return <FeedbackContext.Provider value={value}>
    {children}
    <div className="toasts" aria-live="polite">
      {toasts.map(toast => <div key={toast.id} className={`toast ${toast.error ? "error" : ""}`} role={toast.error ? "alert" : "status"}>
        <p>{toast.text}</p>
        {toast.actions?.map(action => <button key={action.label} type="button" className="btn small"
          onClick={() => { action.run(); dismiss(toast.id) }}>{action.label}</button>)}
        <button type="button" className="btn small icon ghost" aria-label={t("components.toast.dismiss")} onClick={() => dismiss(toast.id)}><X size={14}/></button>
      </div>)}
    </div>
    {dialog && <ConfirmDialog {...dialog} close={ok => { dialog.resolve(ok); setDialog(null) }}/>}
  </FeedbackContext.Provider>
}

function ConfirmDialog({ title, body, confirm, danger, close }: ConfirmOptions & { close: (ok: boolean) => void }) {
  const t = useT()
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { ref.current?.showModal() }, [])
  return <dialog ref={ref} className="confirm" onCancel={() => close(false)} aria-labelledby="confirm-title">
    <div className="body"><h2 id="confirm-title">{title}</h2><p>{body}</p></div>
    <div className="actions">
      <button type="button" className="btn" onClick={() => close(false)} autoFocus>{t("components.dialog.cancel")}</button>
      <button type="button" className={`btn ${danger ? "danger solid" : "primary"}`} onClick={() => close(true)}>{confirm}</button>
    </div>
  </dialog>
}

export function useFeedback() {
  const context = useContext(FeedbackContext)
  // ui-text-ignore: a developer error that never reaches a user, so it stays in English
  if (!context) throw new Error("useFeedback needs a FeedbackProvider")
  return context
}
