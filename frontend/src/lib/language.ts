import { useSyncExternalStore } from "react"
import { storageKey } from "./storage"

/** The languages the catalog in src/i18n has; "system" follows the browser, so Windows. */
export type Language = "en" | "de"
export type LanguageSetting = "system" | Language
const KEY = storageKey("language")
const listeners = new Set<() => void>()

/** Each language named in itself, as a language picker shows it whatever the current language. */
export const LANGUAGE_NAMES = { en: "English", de: "Deutsch" } as const satisfies Record<Language, string>

// A language chosen against the system's gets one fixed region. English gets en-GB: day-first dates
// like German ones, and the euro written "€1,234.56".
const LANGUAGE_LOCALES = { en: "en-GB", de: "de-DE" } as const satisfies Record<Language, string>

// localStorage is missing outside a browser (vitest runs in Node), so the setting also lives here.
const storage = typeof localStorage === "undefined" ? undefined : localStorage
const stored = storage?.getItem(KEY)
let setting: LanguageSetting = stored === "en" || stored === "de" ? stored : "system"

// Before format.ts read the setting, every number followed navigator.language with this fallback.
const systemLocale = () => (typeof navigator === "undefined" ? "" : navigator.language) || "de-DE"
const primary = (locale: string) => locale.toLowerCase().split("-")[0]

export const languageSetting = () => setting

/** The language the UI text is shown in: the chosen one, or the system's when the catalog has it. */
export function language(): Language {
  if (setting !== "system") return setting
  return primary(systemLocale()) === "de" ? "de" : "en"
}

/**
 * The locale numbers and dates are formatted in. "system" keeps the system's own (fr-FR stays fr-FR,
 * though the text is English); a chosen language keeps the system's region when it is that language
 * (de-AT stays de-AT), else takes the language's default region.
 */
export function locale(): string {
  const system = systemLocale()
  if (setting === "system" || primary(system) === setting) return system
  return LANGUAGE_LOCALES[setting]
}

function apply() {
  if (typeof document !== "undefined") document.documentElement.lang = language()
  listeners.forEach(listener => listener())
}

export function setLanguageSetting(next: LanguageSetting) {
  setting = next
  if (next === "system") storage?.removeItem(KEY)
  else storage?.setItem(KEY, next)
  apply()
}

/** Subscribe to every change of the language, the setting's or the system's own. */
export function onLanguageChange(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// globalThis is the window in a browser; in vitest it is Node's, or a stub without event methods.
globalThis.addEventListener?.("languagechange", apply)
apply()

export const useLanguageSetting = () => useSyncExternalStore(onLanguageChange, languageSetting)
export const useLanguage = () => useSyncExternalStore(onLanguageChange, language)
/** The formatting locale; the app shell remounts its pages when it changes, so cached figures re-format. */
export const useLocale = () => useSyncExternalStore(onLanguageChange, locale)
