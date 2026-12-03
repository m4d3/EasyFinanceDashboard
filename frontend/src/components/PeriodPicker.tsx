import { useT } from "@/i18n"
import { type Period, type PresetKey, presets } from "@/lib/period"

/** Preset ranges plus a custom from/to. Presets count back from the newest booking. */
export function PeriodPicker({ value, onChange, earliest, latest }:
  { value: Period; onChange: (period: Period) => void; earliest: string; latest: string }) {
  const t = useT()
  return <div className="row">
    <select className="select" aria-label={t("components.period.label")} value={value.key}
      onChange={event => onChange({ ...value, key: event.target.value as PresetKey })}>
      {presets.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      <option value="custom">{t("components.period.custom")}</option>
    </select>
    {value.key === "custom" && <>
      <input className="input" type="date" aria-label={t("components.period.from")} min={earliest} max={latest}
        value={value.from ?? earliest} onChange={event => onChange({ ...value, from: event.target.value })}/>
      <span className="faint">{t("components.period.until")}</span>
      <input className="input" type="date" aria-label={t("components.period.to")} min={earliest} max={latest}
        value={value.to ?? latest} onChange={event => onChange({ ...value, to: event.target.value })}/>
    </>}
  </div>
}
