import type { ReactNode } from "react"
import { Link } from "@tanstack/react-router"
import { AlertTriangle, ArrowDownRight, ArrowUpRight, FileUp, Loader2 } from "lucide-react"
import { useT } from "@/i18n"
import { percent } from "@/lib/format"

export function PageHead({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return <header className="page-head">
    <div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
    {children && <div className="toolbar">{children}</div>}
  </header>
}

export function Card({ title, hint, actions, children, className = "" }:
  { title?: ReactNode; hint?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>
    {(title || actions) && <div className="card-head">
      <div><h2>{title}</h2>{hint && <div className="hint">{hint}</div>}</div>{actions}
    </div>}
    <div className="card-body">{children}</div>
  </section>
}

/** Change against a comparison value. `higherIsBetter` decides the colour, never the arrow. */
export function Delta({ now, before, higherIsBetter }: { now: number; before: number; higherIsBetter: boolean }) {
  const t = useT()
  if (!before) return null
  const change = (now - before) / Math.abs(before)
  if (!Number.isFinite(change) || Math.abs(change) < 0.005) return <span className="delta">±0 %</span>
  const good = change > 0 === higherIsBetter
  const Arrow = change > 0 ? ArrowUpRight : ArrowDownRight
  return <span className={`delta ${good ? "good" : "bad"}`}><Arrow size={13} aria-hidden/>{percent(Math.abs(change))}
    <span className="sr-only">{t(change > 0 ? "components.delta.higher" : "components.delta.lower")}</span></span>
}

export function Kpi({ label, value, note, icon }: { label: string; value: ReactNode; note?: ReactNode; icon?: ReactNode }) {
  return <div className="card kpi">
    <div className="kpi-label">{icon}{label}</div>
    <div className="kpi-value">{value}</div>
    {note && <div className="kpi-note">{note}</div>}
  </div>
}

export function Segmented<T extends string>({ value, options, onChange, label }:
  { value: T; options: readonly (readonly [T, string])[]; onChange: (value: T) => void; label: string }) {
  return <div className="segmented" role="group" aria-label={label}>
    {options.map(([key, text]) => <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}
  </div>
}

export function Dot({ color }: { color: string }) {
  return <i className="dot" style={{ background: color }} aria-hidden/>
}

export function Loading({ what }: { what?: string }) {
  const t = useT()
  return <div className="empty" role="status"><Loader2 className="spin" size={22}/><p>{t("components.loading", { what: what ?? t("components.loading.data") })}</p></div>
}

export function Failure({ error, retry }: { error: unknown; retry?: () => void }) {
  const t = useT()
  return <div className="notice error row spread" role="alert">
    <span className="row"><AlertTriangle size={16}/>{error instanceof Error ? error.message : t("components.failure.generic")}</span>
    {retry && <button type="button" className="btn small" onClick={retry}>{t("components.failure.retry")}</button>}
  </div>
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="empty">{icon}<h2>{title}</h2>{children && <p>{children}</p>}{action}</div>
}

export function NoData() {
  const t = useT()
  return <section className="card welcome">
    <span className="brand-mark" style={{ width: 44, height: 44 }}><FileUp size={22}/></span>
    <h1>{t("components.welcome.title")}</h1>
    <ol>
      <li>{t("components.welcome.step1")}</li>
      <li>{t("components.welcome.step2")}</li>
      <li>{t("components.welcome.step3")}</li>
    </ol>
    <Link to="/import" className="btn primary"><FileUp size={16}/>{t("components.welcome.import")}</Link>
  </section>
}

/** A tiny line of the last values, for trend-at-a-glance in lists. */
export function Spark({ values, width = 84, height = 24, color = "var(--series-1)" }:
  { values: number[]; width?: number; height?: number; color?: string }) {
  if (values.length < 2) return null
  const low = Math.min(...values)
  const high = Math.max(...values)
  const span = high - low || 1
  const points = values.map((value, index) =>
    `${(index / (values.length - 1)) * (width - 4) + 2},${height - 3 - ((value - low) / span) * (height - 6)}`).join(" ")
  return <svg className="spark" width={width} height={height} aria-hidden>
    <polyline points={points} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"/>
  </svg>
}

/** Index 0..5 into the sequential blue ramp; 0 means nothing spent. */
export function shade(value: number, max: number) {
  if (value <= 0 || max <= 0) return 0
  return Math.min(5, 1 + Math.floor((value / max) * 4.999))
}

/** The ramp's own swatches from little to much. Words like "darker" would be wrong in one of the
 * two themes: dark mode steps the ramp the other way, from dim to bright. */
export function HeatLegend() {
  const t = useT()
  return <span className="heat-legend" aria-label={t("components.heat.label")}>
    {t("components.heat.less")}{[1, 2, 3, 4, 5].map(level => <i key={level} style={{ background: `var(--seq-${level})` }}/>)}{t("components.heat.more")}
  </span>
}
