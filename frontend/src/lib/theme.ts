import { useSyncExternalStore } from "react"
import { storageKey } from "./storage"

export type ThemeSetting = "system" | "light" | "dark"
const KEY = storageKey("theme")
const media = window.matchMedia("(prefers-color-scheme: dark)")
const listeners = new Set<() => void>()

export function themeSetting(): ThemeSetting {
  const stored = localStorage.getItem(KEY)
  return stored === "light" || stored === "dark" ? stored : "system"
}

function resolved(): "light" | "dark" {
  const setting = themeSetting()
  return setting === "system" ? (media.matches ? "dark" : "light") : setting
}

function apply() {
  document.documentElement.dataset.theme = resolved()
  listeners.forEach(listener => listener())
}

export function setThemeSetting(setting: ThemeSetting) {
  if (setting === "system") localStorage.removeItem(KEY)
  else localStorage.setItem(KEY, setting)
  apply()
}

media.addEventListener("change", apply)
apply()

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** The theme actually shown; charts re-read their colours when it changes. */
export const useResolvedTheme = () => useSyncExternalStore(subscribe, resolved)
export const useThemeSetting = () => useSyncExternalStore(subscribe, themeSetting)

/** Read a design token, so charts drawn on canvas/SVG use the same colours as CSS. */
export function token(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()
}
