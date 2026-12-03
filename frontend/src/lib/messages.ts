import { isMessageKey, type Params, t } from "@/i18n"

/**
 * The text of an API message code (backend/app/messages.py) in the current language, its params
 * filled in. A code the catalog has no text for -- one a newer backend added, or none at all --
 * shows `fallback`, the English text the API sent beside the code.
 */
export function messageText(code: unknown, params: Params | undefined, fallback: string): string {
  const key = `messages.${String(code)}`
  return typeof code === "string" && isMessageKey(key) ? t(key, params) : fallback
}
