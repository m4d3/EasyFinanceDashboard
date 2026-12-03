import { money } from "@/lib/format"

/** A recurring series' typical amount, signed and in the series' own currency (a USD series is not euros). */
export const recurringAmount = (series: { typical_amount_cents: number; currency: string }) =>
  money(series.typical_amount_cents, { sign: true, currency: series.currency })
