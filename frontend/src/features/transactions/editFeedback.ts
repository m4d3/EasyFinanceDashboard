import { t } from "@/i18n"

/** "for 3 bookings", from what the server edited; names the ones that vanished since the selection. The
 * split bookings a category change left alone (`skipped`, counted among `updated`) are not among them. */
export function reachedText(selected: number[], updated: number, skipped = 0) {
  const missing = new Set(selected).size - updated
  const reached = t("transactions.toast.reached", { n: updated - skipped })
  return missing > 0 ? t("transactions.toast.vanished", { n: missing, reached }) : reached
}

/** The sentence after a category change that left `skipped` split bookings alone; empty when none. */
export const keptSplitText = (skipped: number) => skipped > 0 ? t("transactions.toast.keptSplit", { n: skipped }) : ""
