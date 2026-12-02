import { describe, expect, it } from "vitest"
import { monthsBetween, previousRange, resolvePeriod, shiftMonths } from "./period"

const EARLIEST = "2023-05-14"
const LATEST = "2025-03-18"

describe("resolvePeriod", () => {
  it.each([
    ["month", { from: "2025-03-01", to: "2025-03-18" }],
    ["last-month", { from: "2025-02-01", to: "2025-02-28" }],
    ["3m", { from: "2025-01-01", to: "2025-03-31" }],
    ["12m", { from: "2024-04-01", to: "2025-03-31" }],
    ["ytd", { from: "2025-01-01", to: "2025-03-18" }],
    ["last-year", { from: "2024-01-01", to: "2024-12-31" }],
    ["all", { from: EARLIEST, to: LATEST }],
  ] as const)("anchors %s to the newest booking", (key, range) => {
    expect(resolvePeriod({ key }, EARLIEST, LATEST)).toEqual(range)
  })

  it("fills an open custom range from the bookings", () => {
    expect(resolvePeriod({ key: "custom", from: "2024-06-01" }, EARLIEST, LATEST)).toEqual({ from: "2024-06-01", to: LATEST })
  })
})

describe("month arithmetic", () => {
  it("clamps a shifted day to the target month's length", () => {
    expect(shiftMonths("2025-03-31", -1)).toBe("2025-02-28")
    expect(shiftMonths("2024-03-31", -1)).toBe("2024-02-29")
  })

  it("lists every month a range touches", () => {
    expect(monthsBetween("2024-11-30", "2025-02-01")).toEqual(["2024-11", "2024-12", "2025-01", "2025-02"])
  })

  it("compares with an equally long stretch that ends before the range starts", () => {
    expect(previousRange({ from: "2025-01-01", to: "2025-03-31" })).toEqual({ from: "2024-10-01", to: "2024-12-31" })
    expect(previousRange({ from: "2025-03-01", to: "2025-03-18" })).toEqual({ from: "2025-02-01", to: "2025-02-18" })
  })
})
