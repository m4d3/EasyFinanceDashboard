import { describe, expect, it, vi } from "vitest"

// The option builders import EChart.tsx, whose theme module reads the colour scheme, the stored
// theme and the root element at load time. The unit tests run in Node without a DOM, so answer
// those three before the imports run.
vi.hoisted(() => {
  Object.assign(globalThis, {
    window: { matchMedia: () => ({ matches: false, addEventListener: () => {} }) },
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    document: { documentElement: { dataset: {} } },
  })
})

import { flowOption, treemapOption } from "@/components/charts"
import type { Palette } from "@/components/EChart"
import { escapeHtml } from "./format"
import type { CategoryAmount } from "./stats"

// The builders only copy colours into the option, so any string stands in for each one.
const colors = new Proxy({}, { get: () => "#123456" }) as Palette
const hostile = "<img src=x onerror=alert(1)>"
const spending: CategoryAmount[] = [{ id: 1, name: hostile, color: "#000", group: `Fish & "Chips"`, amount: 500, count: 1, share: 1 }]

type Formatter = (params: unknown) => string
const tooltipOf = (option: unknown) => ((option as { tooltip: { formatter: Formatter } }).tooltip.formatter)

describe("escapeHtml", () => {
  it("escapes the five characters that can open markup", () => {
    expect(escapeHtml(`&<>"'`)).toBe("&amp;&lt;&gt;&quot;&#39;")
  })
})

type TreemapSeries = {
  left: number; top: number; right: number; bottom: number; width?: unknown; height?: unknown; visibleMin?: number
  upperLabel?: unknown; label: { overflow: string }; levels: { upperLabel?: { show: boolean; overflow?: string } }[]
  data: { name: string; children?: { name: string }[] }[]
}
const treemapSeries = (items: CategoryAmount[]) => (treemapOption(items, colors) as { series: TreemapSeries[] }).series[0]
const entry = (id: number, name: string, group: string, amount: number): CategoryAmount => ({ id, name, color: "#000", group, amount, count: 1, share: 0 })

describe("treemap layout", () => {
  it("fills the frame from edge to edge instead of ECharts' centred 80 % box", () => {
    const series = treemapSeries(spending)
    expect([series.left, series.top, series.right, series.bottom]).toEqual([0, 0, 0, 0])
    expect(series.width).toBeUndefined()
    expect(series.height).toBeUndefined()
  })

  it("cuts labels to their rectangle and keeps every category, however small", () => {
    const series = treemapSeries(spending)
    expect(series.label.overflow).toBe("truncate")
    expect(series.levels[1].upperLabel?.overflow).toBe("truncate")
    expect(series.visibleMin).toBeUndefined()
    expect(series.upperLabel).toBeUndefined()
  })

  it("puts the header strip on the category groups, not on ECharts' invisible root", () => {
    // levels[0] is the root: a header there drew an empty grey bar across the top of the chart.
    const series = treemapSeries(spending)
    expect(series.levels[0].upperLabel?.show).toBe(false)
    expect(series.levels[1].upperLabel?.show).toBe(true)
  })

  it("draws a group of one category as that category, so no header strip can cover it", () => {
    const series = treemapSeries([entry(1, "Rent", "Fixed costs", 900), entry(2, "Power", "Fixed costs", 90), entry(3, "Cash", "Other", 30)])
    expect(series.data.map(node => node.name)).toEqual(["Fixed costs", "Cash"])
    expect(series.data[1].children).toBeUndefined()
  })

  it("holds only the categories it is given, so a month shows nothing from another month", () => {
    const january = [entry(1, "Rent", "Home", 900), entry(2, "Bread", "Food", 40)]
    const february = [entry(3, "Cinema", "Fun", 25)]
    // Category names wherever they sit: a group of one is drawn as its category, without a parent.
    const names = (items: CategoryAmount[]) => treemapSeries(items).data.flatMap(node => node.children ?? [node]).map(node => node.name)
    expect(names(january)).toEqual(["Rent", "Bread"])
    expect(names(february)).toEqual(["Cinema"])
  })
})

describe("chart tooltips", () => {
  it("escape category and group names in the money flow", () => {
    const tip = tooltipOf(flowOption([], spending, colors))
    const html = tip({ data: { source: "mid:Money in", target: `out:${hostile}` }, name: "", value: 500 })
    expect(html).not.toContain("<img")
    expect(html).toContain("&lt;img src=x onerror=alert(1)&gt;")
    expect(tip({ data: {}, name: `out:${hostile}`, value: 500 })).not.toContain("<img")
  })

  it("escape the names on a treemap path", () => {
    const tip = tooltipOf(treemapOption(spending, colors))
    const html = tip({ name: hostile, value: 500, treePathInfo: [{ name: "" }, { name: `Fish & "Chips"` }, { name: hostile }] })
    expect(html).not.toContain("<img")
    expect(html).toContain("Fish &amp; &quot;Chips&quot; › &lt;img")
  })
})
