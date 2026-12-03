import { useMemo } from "react"
import { forecastOption } from "@/components/charts"
import { EChart } from "@/components/EChart"
import { Card } from "@/components/ui"
import { useT } from "@/i18n"
import { type Forecast, forecastLine } from "@/lib/forecast"
import { formatDate, money } from "@/lib/format"

/** What the one chosen account is expected to hold over the next 35 days, from its scheduled payments only.
 * `forecast` is null while All accounts is chosen: a balance needs one account. */
export function ForecastCard({ forecast }: { forecast: Forecast | null }) {
  const t = useT()
  const line = useMemo(() => forecast ? forecastLine(forecast) : [], [forecast])
  const chart = useMemo(() => (colors: Parameters<typeof forecastOption>[2]) =>
    forecastOption(line, forecast?.lowest ?? null, colors), [line, forecast?.lowest])
  const title = <>{t("recurring.forecast.title")} <span className="badge">{t("recurring.forecast.basis")}</span></>
  if (!forecast) return <Card title={title}><p className="faint">{t("recurring.forecast.chooseAccount")}</p></Card>
  const { asOf, until, startCents } = forecast
  if (asOf === null || until === null) return <Card title={title}><p className="faint">{t("recurring.forecast.noBookings")}</p></Card>

  return <Card title={title} hint={t("recurring.forecast.hint", { from: formatDate(asOf, "medium"), to: formatDate(until, "medium") })}>
    {startCents === null
      ? <p className="faint" role="status">{t("recurring.forecast.unknownBalance", { date: formatDate(asOf, "medium") })}</p>
      : <>
        <p>{t("recurring.forecast.start", { date: formatDate(asOf, "medium"), amount: money(startCents) })}
          {forecast.lowest && <> · <strong>{t("recurring.forecast.lowest", { amount: money(forecast.lowest.closeCents), date: formatDate(forecast.lowest.date, "medium") })}</strong></>}</p>
        {forecast.days.length > 0
          ? <EChart build={chart} height={240} label={t("recurring.forecast.chart")}/>
          : <p className="faint">{t("recurring.forecast.empty", { amount: money(startCents) })}</p>}
      </>}
    <div className="rank-list upcoming">
      {forecast.days.map(day => <div key={day.date} className="rank">
        <span className="rank-name"><span>{day.movements.map(item => `${item.name} ${money(item.amountCents, { sign: true })}`).join(" · ")}</span></span>
        <span className="rank-value" title={t("recurring.forecast.col.balance")}>{day.closeCents === null ? "–" : money(day.closeCents)}</span>
        <span className="rank-meta">{formatDate(day.date, "weekday")}</span>
      </div>)}
    </div>
    {forecast.foreignCount > 0 && <p className="faint" role="status">{t("recurring.forecast.foreign", { n: forecast.foreignCount })}</p>}
    {forecast.overdueCount > 0 && <p className="faint" role="status">{t("recurring.forecast.overdue", { n: forecast.overdueCount })}</p>}
  </Card>
}
