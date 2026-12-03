import type { ColumnMapping } from "@/api/generated"
import { t } from "@/i18n"
import type { PendingFile } from "./FilePreview"

/** A chosen file plus what the page needs to tell an old preview response from the current one. */
export interface Pending extends PendingFile {
  /** Never reused, so a response for a replaced or cancelled file finds nothing to overwrite. */
  id: number
  /** Counts this file's preview requests; only the response to the latest one may be applied. */
  request: number
  /** A preview for the current choices is on its way, so the shown counts do not match them yet. */
  checking?: boolean
}

let lastId = 0
export const nextId = () => ++lastId

/** Applies the owner's edit; `reload` starts a new preview request for it. */
export function edit(list: Pending[], id: number, update: Partial<PendingFile>, reload: boolean): Pending[] {
  return list.map(item => item.id !== id ? item : {
    ...item, ...update,
    ...(reload ? { request: item.request + 1, checking: true } : {}),
  })
}

/** Applies a new column assignment. A preview on its way was asked for the old one, so the request
 *  count moves on either way; an incomplete assignment also drops the shown preview, so the import
 *  cannot send it. `complete` says whether a new preview is being asked for. */
export function remap(list: Pending[], id: number, mapping: ColumnMapping, complete: boolean): Pending[] {
  return list.map(item => item.id !== id ? item : {
    ...item, mapping, request: item.request + 1, checking: complete,
    ...(complete ? {} : { preview: undefined, error: undefined }),
  })
}

/** Merges a preview response into the latest selection: only the preview fields, and only when
 *  the file still exists and `request` is its newest. Anything else was superseded and is dropped. */
export function applyPreview(list: Pending[], id: number, request: number, result: Pick<PendingFile, "preview" | "error">): Pending[] {
  return list.map(item => item.id !== id || item.request !== request ? item
    : { ...item, preview: result.preview, error: result.error, checking: false })
}

export interface Source {
  name: string
  read: () => Promise<string>
}

const reason = (error: unknown) => error instanceof Error ? error.message : String(error)

/** Reads and previews each source in turn. A file that cannot be read becomes an entry with its own
 *  error, so one bad file neither hides its neighbours nor leaves the page waiting. */
export async function loadFiles(sources: Source[], preview: (file: Pending) => Promise<Pending>): Promise<Pending[]> {
  const loaded: Pending[] = []
  for (const source of sources) {
    const base = { id: nextId(), request: 0, name: source.name }
    try {
      loaded.push(await preview({ ...base, content: await source.read() }))
    } catch (error) {
      loaded.push({ ...base, content: "", error: t("import.readError", { name: source.name, reason: reason(error) }) })
    }
  }
  return loaded
}
