import { type Period, type PresetKey, presets } from "@/lib/period"

/** Preset ranges plus a custom from/to. Presets count back from the newest booking. */
export function PeriodPicker({ value, onChange, earliest, latest }:
  { value: Period; onChange: (period: Period) => void; earliest: string; latest: string }) {
  return <div className="row">
    <select className="select" aria-label="Period" value={value.key}
      onChange={event => onChange({ ...value, key: event.target.value as PresetKey })}>
      {presets.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      <option value="custom">Custom range…</option>
    </select>
    {value.key === "custom" && <>
      <input className="input" type="date" aria-label="From date" min={earliest} max={latest}
        value={value.from ?? earliest} onChange={event => onChange({ ...value, from: event.target.value })}/>
      <span className="faint">to</span>
      <input className="input" type="date" aria-label="To date" min={earliest} max={latest}
        value={value.to ?? latest} onChange={event => onChange({ ...value, to: event.target.value })}/>
    </>}
  </div>
}
