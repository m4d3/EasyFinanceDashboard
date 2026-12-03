/** ECharts option builders shared by the analysis pages. Each takes plain data plus
 * the current palette and returns an option; nothing here reads the DOM. */
import type { EChartsCoreOption } from "echarts/core"
import { t } from "@/i18n"
import { escapeHtml, formatDate, money, wholeMoney } from "@/lib/format"
import { type BalancePoint, type CategoryAmount, type MonthFlow, byGroup } from "@/lib/stats"
import { spendingTree } from "@/lib/spendingTree"
import { type Palette, axisStyle, baseOption } from "./EChart"

const compact = (cents: number) => money(cents, { compact: true })
type Tip = { seriesName: string; value: number | [string, number]; marker: string; axisValueLabel?: string; name?: string }

function axisTooltip(params: Tip[]) {
  const head = params[0]?.axisValueLabel ?? params[0]?.name ?? ""
  return `<b>${head}</b><br/>` + params.map(item =>
    `${item.marker}${item.seriesName}: <b>${money(Array.isArray(item.value) ? item.value[1] : item.value)}</b>`).join("<br/>")
}

/** Income and spending as paired bars per month with net as a line: one money axis. */
export function cashFlowOption(flows: MonthFlow[], colors: Palette, extra?: { name: string; values: number[] }): EChartsCoreOption {
  const axis = axisStyle(colors)
  return {
    ...baseOption(colors),
    legend: { show: false },
    tooltip: { ...baseOption(colors).tooltip as object, trigger: "axis", axisPointer: { type: "shadow" }, formatter: axisTooltip },
    xAxis: { type: "category", data: flows.map(flow => formatDate(`${flow.month}-01`, "month")), ...axis, splitLine: { show: false } },
    yAxis: { type: "value", ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: compact } },
    series: [
      { name: t("components.chart.income"), type: "bar", data: flows.map(flow => flow.income), itemStyle: { color: colors.income, borderRadius: [4, 4, 0, 0] }, barGap: "8%", barMaxWidth: 22 },
      { name: t("components.chart.spending"), type: "bar", data: flows.map(flow => flow.spending), itemStyle: { color: colors.spending, borderRadius: [4, 4, 0, 0] }, barMaxWidth: 22 },
      { name: t("components.chart.net"), type: "line", data: flows.map(flow => flow.net), symbol: "circle", symbolSize: 7,
        lineStyle: { color: colors.net, width: 2 }, itemStyle: { color: colors.net, borderColor: colors.card, borderWidth: 2 } },
      ...(extra ? [{ name: extra.name, type: "line", data: extra.values, symbol: "none",
        lineStyle: { color: colors.spending, width: 2, type: "dashed" }, itemStyle: { color: colors.spending } }] : []),
    ],
  }
}

/** An unknown day (`null`) leaves a gap in the line instead of a drop to zero. */
export function balanceOption(points: BalancePoint[], colors: Palette): EChartsCoreOption {
  const axis = axisStyle(colors)
  const shown = (cents: number | null) => cents === null ? t("components.chart.unknown") : money(cents)
  return {
    ...baseOption(colors),
    tooltip: { ...baseOption(colors).tooltip as object, trigger: "axis",
      formatter: (params: Tip[]) => `<b>${formatDate(String((params[0].value as BalancePoint)[0]), "medium")}</b><br/>`
        + t("components.chart.balanceTip", { amount: `<b>${shown((params[0].value as BalancePoint)[1])}</b>` }) },
    xAxis: { type: "time", min: "dataMin", max: "dataMax", ...axis, splitLine: { show: false },
      axisLabel: { ...axis.axisLabel, formatter: (value: number) => formatDate(new Date(value).toISOString().slice(0, 10), "month") } },
    yAxis: { type: "value", scale: true, ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: compact } },
    series: [{ name: t("components.chart.balance"), type: "line", data: points, showSymbol: false, step: "end",
      lineStyle: { color: colors.series, width: 2 },
      areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [
        { offset: 0, color: `${colors.series}40` }, { offset: 1, color: `${colors.series}00` }] } } }],
  }
}

/** An account's projected balance: a step line (the balance holds until the next movement) from the
 * booked close, dashed because it is an expectation, with the lowest projected close marked. */
export function forecastOption(points: [string, number][], lowest: { date: string; closeCents: number } | null, colors: Palette): EChartsCoreOption {
  const option = balanceOption(points, colors) as { series: { name: string }[] }
  const line = { name: t("components.chart.balance"), type: "line", data: points, showSymbol: false, step: "end",
    lineStyle: { color: colors.series, width: 2, type: "dashed" } }
  const mark = lowest ? [{ name: t("components.chart.balance"), type: "line", data: [[lowest.date, lowest.closeCents]], symbol: "circle", symbolSize: 11,
    lineStyle: { opacity: 0 }, itemStyle: { color: colors.spending, borderColor: colors.card, borderWidth: 2 }, tooltip: { show: false }, z: 5 }] : []
  return { ...option, series: [line, ...mark] }
}

/** Where the money went: income sources -> budget -> spending groups (+ saved). */
export function flowOption(income: CategoryAmount[], spending: CategoryAmount[], colors: Palette): EChartsCoreOption {
  const totalIn = income.reduce((sum, item) => sum + item.amount, 0)
  const totalOut = spending.reduce((sum, item) => sum + item.amount, 0)
  // ECharts' sankey crashes ("setting 'dataIndex'") on two nodes with one name, so every node
  // gets a column prefix and repeated names merge their amounts instead of adding a node.
  const nodes = new Map<string, { name: string; itemStyle: { color: string } }>()
  const links = new Map<string, { source: string; target: string; value: number }>()
  const node = (name: string, color: string) => { if (!nodes.has(name)) nodes.set(name, { name, itemStyle: { color } }) }
  const link = (source: string, target: string, value: number) => {
    const key = `${source}\u0000${target}`
    const entry = links.get(key) ?? { source, target, value: 0 }
    entry.value += value
    links.set(key, entry)
  }
  const budget = `mid:${t("components.chart.moneyIn")}`
  node(budget, colors.net)
  if (totalOut > totalIn) {
    const reserves = `in:${t("components.chart.fromReserves")}`
    node(reserves, colors.faint)
    link(reserves, budget, totalOut - totalIn)
  }
  for (const item of income) {
    node(`in:${item.name}`, item.color)
    link(`in:${item.name}`, budget, item.amount)
  }
  for (const { group, amount, categories } of byGroup(spending)) {
    // A group takes the colour of its largest category.
    node(`out:${group}`, categories[0].color)
    link(budget, `out:${group}`, amount)
  }
  if (totalIn > totalOut) {
    const saved = `out:${t("components.chart.saved")}`
    node(saved, colors.income)
    link(budget, saved, totalIn - totalOut)
  }
  const label = (name: string) => name.slice(name.indexOf(":") + 1)
  const tipLabel = (name: string) => escapeHtml(label(name))
  return {
    ...baseOption(colors),
    tooltip: { ...baseOption(colors).tooltip as object, trigger: "item",
      formatter: (params: { data: { source?: string; target?: string; value?: number; name?: string }; value: number; name: string }) =>
        params.data.source ? `${tipLabel(params.data.source)} → ${tipLabel(params.data.target ?? "")}: <b>${money(params.value)}</b>`
          : `${tipLabel(params.name)}: <b>${money(params.value)}</b>` },
    series: [{
      type: "sankey", left: 4, right: 150, top: 8, bottom: 8, nodeGap: 10, nodeWidth: 12, draggable: false,
      emphasis: { focus: "adjacency" }, data: [...nodes.values()], links: [...links.values()],
      lineStyle: { color: "gradient", opacity: 0.28, curveness: 0.5 },
      // Whole euros: German compact notation keeps one decimal ("14.039,5 €"), unlike every other amount.
      label: { color: colors.text, fontSize: 12, formatter: (params: { name: string; value: number }) => `${label(params.name)}  ${wholeMoney(params.value)}` },
    }],
  }
}

/** Spending by category group as nested rectangles. The layout is pinned to the full frame and every
 * label is cut to its rectangle, so nothing is drawn outside the chart or over a neighbour. */
export function treemapOption(spending: CategoryAmount[], colors: Palette): EChartsCoreOption {
  return {
    ...baseOption(colors),
    tooltip: { ...baseOption(colors).tooltip as object, formatter: (params: { name: string; value: number; treePathInfo: { name: string }[] }) =>
      `${params.treePathInfo.slice(1).map(node => escapeHtml(node.name)).join(" › ")}: <b>${money(params.value)}</b>` },
    series: [{
      type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false },
      // ECharts' treemap defaults to a centred box of 80 % x 80 %, and `width`/`height: 100%` alone keeps
      // that centring and adds none of the inset the rectangle borders need; edge offsets fill the frame.
      left: 0, top: 0, right: 0, bottom: 0,
      itemStyle: { borderColor: colors.card, borderWidth: 2, gapWidth: 2, borderRadius: 4 },
      // levels[0] is ECharts' invisible root, levels[1] the category groups, levels[2] the categories.
      // Only the groups carry the 22 px header strip: on the root it drew an empty bar over the chart.
      levels: [{ itemStyle: { borderWidth: 0, gapWidth: 4 }, upperLabel: { show: false } },
        { itemStyle: { borderColor: colors.muted, borderWidth: 2, gapWidth: 2 },
          upperLabel: { show: true, height: 22, color: colors.text, fontWeight: 600, overflow: "truncate", ellipsis: "…" } },
        { itemStyle: { borderColor: colors.card, borderWidth: 1, gapWidth: 1 } }],
      // A dark halo keeps white labels readable on the light hues (yellow, aqua) of the palette.
      // `truncate` cuts a label at its rectangle's width; one that does not fit in height is hidden.
      // lineHeight: at the default the name and the amount overlapped (measured in a 1920 px screenshot).
      label: { color: "#fff", textBorderColor: "rgba(0,0,0,.45)", textBorderWidth: 2, fontSize: 12, lineHeight: 16, overflow: "truncate", ellipsis: "…",
        formatter: (params: { name: string; value: number }) => `${params.name}\n${wholeMoney(params.value)}` },
      // The same tree the "View as table" control lists, so the table can never disagree with the chart.
      data: spendingTree(spending).groups.map(({ group, amount, leaves: categories }) => {
        const leaves = categories.map(item => ({ name: item.name, value: item.amount, categoryId: item.id, itemStyle: { color: item.color } }))
        // A group of one is drawn as its category: on a small group the header strip covered the category.
        return leaves.length === 1 ? leaves[0] : { name: group, value: amount, itemStyle: { color: colors.muted }, children: leaves }
      }),
    }],
  }
}

/** Running spending through a month against comparison lines; a null value leaves that day undrawn. */
export function cumulativeOption(days: number, lines: { name: string; values: (number | null)[]; color: string; dashed?: boolean }[], colors: Palette): EChartsCoreOption {
  const axis = axisStyle(colors)
  return {
    ...baseOption(colors),
    tooltip: { ...baseOption(colors).tooltip as object, trigger: "axis",
      formatter: (params: Tip[]) => `<b>${t("components.chart.day", { day: params[0]?.name ?? "" })}</b><br/>` + params.map(item => `${item.marker}${item.seriesName}: <b>${money(item.value as number)}</b>`).join("<br/>") },
    xAxis: { type: "category", data: Array.from({ length: days }, (_, index) => String(index + 1)), ...axis, splitLine: { show: false } },
    yAxis: { type: "value", ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: compact } },
    series: lines.map(line => ({ name: line.name, type: "line", data: line.values, showSymbol: false,
      lineStyle: { color: line.color, width: 2, type: line.dashed ? "dashed" : "solid" }, itemStyle: { color: line.color } })),
  }
}
