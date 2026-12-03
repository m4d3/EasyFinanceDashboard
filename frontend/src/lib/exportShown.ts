/** Export of the bookings the Transactions page shows: the page sends the ids of its COMPLETE ordered list
 * (not the few rows the virtualiser has mounted) and the server writes the file, so the CSV formatting is
 * the one the full export uses. The ids travel in the request body, never in the address. */
import * as sdk from "@/api/generated"
import type { Transaction } from "@/api/generated"
import { call } from "./api"
import type { TxSearch } from "./filters"

/** The ids of the displayed rows, in display order. */
export const shownIds = (rows: Transaction[]) => rows.map(tx => tx.id)

const FALLBACK_NAME = "finance-dashboard-results.csv"

/** The file name the server proposed in its Content-Disposition header. */
export function proposedName(disposition: string | null) {
  return /filename="([^"\\]+)"/.exec(disposition ?? "")?.[1] ?? FALLBACK_NAME
}

/** The page's category filter as the server needs it to write only the matching parts of a split booking,
 * so the file sums to the page total (`matchedCents`). Empty when the page filters by no category. */
export function categoryFilter(search: Pick<TxSearch, "categories" | "uncategorised">) {
  return { ...(search.categories ? { categories: search.categories } : {}), ...(search.uncategorised ? { uncategorised: true } : {}) }
}

/** Ask the server for the CSV of `ids` and hand it to the browser as a download. Throws the API's
 * readable error when the server refuses, e.g. when a booking was deleted after the page loaded. */
export async function exportShown(ids: number[], search: Pick<TxSearch, "categories" | "uncategorised"> = {}) {
  // Read as a blob: decoding to text would drop the byte-order mark that makes Excel read UTF-8.
  const result = await sdk.exportTransactionSelection({ body: { ids, ...categoryFilter(search) }, parseAs: "blob" })
  // The schema types a CSV body as unknown; with parseAs "blob" it is the file.
  const file = await call<Blob>(Promise.resolve(result as { data?: Blob; error?: unknown; response?: Response }))
  const link = document.createElement("a")
  const address = URL.createObjectURL(file)
  link.href = address
  link.download = proposedName(result.response?.headers.get("Content-Disposition") ?? null)
  link.click()
  // Revoked later: some browsers cancel a download whose address vanishes in the same tick.
  setTimeout(() => URL.revokeObjectURL(address), 10_000)
}
