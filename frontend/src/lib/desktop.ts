import { useEffect, useState } from "react"

/** What the packaged window offers the page (scripts/windows_entry.py, WindowApi). */
interface WindowApi { choose_folder: () => Promise<string | null> }

declare global {
  interface Window { pywebview?: { api?: Partial<WindowApi> } }
}

const folderDialog = () => window.pywebview?.api?.choose_folder

/** The packaged window's folder dialog, or null in a normal browser. pywebview attaches its API
 *  after the page has loaded and announces it with a "pywebviewready" event. */
export function useFolderDialog(): (() => Promise<string | null>) | null {
  const [ready, setReady] = useState(() => Boolean(folderDialog()))
  useEffect(() => {
    if (ready) return
    const check = () => setReady(Boolean(folderDialog()))
    window.addEventListener("pywebviewready", check)
    return () => window.removeEventListener("pywebviewready", check)
  }, [ready])
  return ready ? () => folderDialog()!() : null
}
