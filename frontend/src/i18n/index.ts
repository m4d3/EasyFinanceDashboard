import { type Language, language, locale, useLanguage } from "@/lib/language"
import { de } from "./de"
import { en, type Messages } from "./en"
import type { Message, PluralMessage } from "./types"

export type { Messages }
export type MessageKey = keyof Messages
export type Params = Record<string, string | number>
/** A plural message needs its count as `n`; any other message takes optional {name} values. */
type Args<K extends MessageKey> = Messages[K] extends PluralMessage ? [params: Params & { n: number }] : [params?: Params]

const catalogs: Record<Language, Messages> = { en, de }

// One PluralRules and one NumberFormat per tag: building them costs more than using them (format.ts).
const pluralRules = new Map<string, Intl.PluralRules>()
const numberFormats = new Map<string, Intl.NumberFormat>()
const rulesFor = (tag: string) => pluralRules.get(tag) ?? pluralRules.set(tag, new Intl.PluralRules(tag)).get(tag)!
const numbersFor = (tag: string) => numberFormats.get(tag) ?? numberFormats.set(tag, new Intl.NumberFormat(tag)).get(tag)!

/**
 * Fill one message: pick the plural form for `n` by the text language's rules, then replace each
 * {name} by its value, numbers in the formatting locale ("1.234 Buchungen"). A {name} with no value
 * stays visible, so a missing parameter shows on screen instead of vanishing.
 */
export function formatMessage(message: Message, params: Params, textLanguage: string, numberLocale: string) {
  const text = typeof message === "string" ? message
    : (message as Record<string, string>)[rulesFor(textLanguage).select(Number(params.n))] ?? message.other
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name]
    if (value === undefined) return whole
    return typeof value === "number" ? numbersFor(numberLocale).format(value) : value
  })
}

/** The text of `key` in the current language. A typo in the key is a tsc error. */
export function t<K extends MessageKey>(key: K, ...[params = {}]: Args<K>): string {
  return formatMessage(catalogs[language()][key], params, language(), locale())
}

/** Whether the catalog has `key`, for a key built from data such as an API message code. */
export const isMessageKey = (key: string): key is MessageKey => Object.hasOwn(en, key)

/** `t` for a component: the component re-renders when the language changes, no reload needed. */
export function useT() {
  useLanguage()
  return t
}
