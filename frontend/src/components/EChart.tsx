import { useEffect, useRef, useState } from "react"
import { BarChart, LineChart, SankeyChart, TreemapChart } from "echarts/charts"
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components"
import * as echarts from "echarts/core"
import type { ECElementEvent, EChartsCoreOption } from "echarts/core"
import { SVGRenderer } from "echarts/renderers"
import { useT } from "@/i18n"
import { token, useResolvedTheme } from "@/lib/theme"

// Only the chart types the app draws are bundled (~1/3 of the full library).
echarts.use([BarChart, LineChart, SankeyChart, TreemapChart, GridComponent, LegendComponent,
  MarkLineComponent, TooltipComponent, SVGRenderer])

export interface Palette {
  text: string; secondary: string; faint: string; border: string; card: string; muted: string
  income: string; spending: string; net: string; accent: string; series: string
}

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)")

function palette(): Palette {
  return {
    text: token("foreground"), secondary: token("secondary"), faint: token("faint"), border: token("border"),
    card: token("card"), muted: token("muted"), income: token("series-income"), spending: token("series-spending"),
    net: token("series-net"), accent: token("accent"), series: token("series-1"),
  }
}

/** Shared axis and tooltip styling, so every chart reads as one system. */
export function baseOption(colors: Palette): EChartsCoreOption {
  return {
    animation: !reducedMotion.matches,
    textStyle: { fontFamily: "DM Sans Variable, system-ui, sans-serif", color: colors.secondary },
    grid: { left: 8, right: 12, top: 16, bottom: 4, containLabel: true },
    tooltip: {
      backgroundColor: colors.card, borderColor: colors.border, textStyle: { color: colors.text, fontSize: 12 },
      extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgb(0 0 0 / .15);",
    },
  }
}

export const axisStyle = (colors: Palette) => ({
  axisLine: { lineStyle: { color: colors.border } },
  axisTick: { show: false },
  axisLabel: { color: colors.faint, fontSize: 11 },
  splitLine: { lineStyle: { color: colors.border, type: "dashed" as const } },
})

interface Props {
  build: (colors: Palette) => EChartsCoreOption
  /** Pixel height, or the minimum height when `fill` is set. */
  height: number
  /** Grow to the free height of a `fill` card instead of leaving empty space below. */
  fill?: boolean
  label: string
  onClick?: (event: ECElementEvent) => void
}

/** An ECharts instance bound to a div. `build` receives the current theme's
 * colours and re-runs when the theme flips, so dark mode is chosen, not inverted. */
export function EChart({ build, height, fill = false, label, onClick }: Props) {
  const t = useT()
  const host = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const theme = useResolvedTheme()
  const click = useRef(onClick)
  click.current = onClick

  useEffect(() => {
    const instance = echarts.init(host.current!, undefined, { renderer: "svg" })
    chart.current = instance
    instance.on("click", event => click.current?.(event as ECElementEvent))
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(host.current!)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [])

  const [failed, setFailed] = useState<string | null>(null)
  useEffect(() => {
    // One chart that cannot draw its data must not take the whole page down with it.
    try {
      chart.current?.setOption(build(palette()), { notMerge: true })
      setFailed(null)
    } catch (error) {
      console.error(`Chart "${label}" failed`, error)
      chart.current?.clear()
      setFailed(error instanceof Error ? error.message : String(error))
    }
  }, [build, theme, label])

  return <div className={`chart-frame${fill ? " fill" : ""}`} style={fill ? { minHeight: height } : undefined}>
    <div ref={host} className="chart" role="img" aria-label={label}
      style={{ height: fill ? undefined : height, cursor: onClick ? "pointer" : undefined }}/>
    {failed && <p className="notice error chart-failed" role="alert">{t("components.chart.failed", { reason: failed })}</p>}
  </div>
}
