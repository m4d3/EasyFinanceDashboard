import { describe, expect, it, vi } from "vitest"

// charts.ts imports EChart.tsx, which reads the colour scheme and the stored theme at load (see charts.test.ts).
vi.hoisted(() => {
  Object.assign(globalThis, {
    window: { matchMedia: () => ({ matches: false, addEventListener: () => {} }) },
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    document: { documentElement: { dataset: {} } },
  })
})

import { forecastOption } from "@/components/charts"
import type { Palette } from "@/components/EChart"

const colors = new Proxy({}, { get: () => "#123456" }) as Palette
type Line = { type: string; step?: string; data: unknown[]; lineStyle: { type?: string } }
const seriesOf = (option: unknown) => (option as { series: Line[] }).series

describe("forecastOption", () => {
  const points: [string, number][] = [["2026-03-02", 50000], ["2026-03-08", 40000], ["2026-04-06", 40000]]

  it("draws a dashed step line through every point", () => {
    const [line] = seriesOf(forecastOption(points, null, colors))
    expect(line).toMatchObject({ type: "line", step: "end", data: points, lineStyle: { type: "dashed" } })
  })

  it("marks the lowest close as one extra point and nothing when there is none", () => {
    expect(seriesOf(forecastOption(points, null, colors))).toHaveLength(1)
    const [, mark] = seriesOf(forecastOption(points, { date: "2026-03-08", closeCents: 40000 }, colors))
    expect(mark.data).toEqual([["2026-03-08", 40000]])
  })
})
