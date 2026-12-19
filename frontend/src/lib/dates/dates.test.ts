import { describe, expect, test } from "vitest"
import { addDays, daysOfWeek, isoDate, mondayOf, weekLabel } from "./dates"

// Months count from 0 in JavaScript: 11 is December.
const THURSDAY = new Date(2026, 11, 17)

describe("isoDate", () => {
  test("pads the month and the day", () => {
    expect(isoDate(new Date(2026, 0, 5))).toBe("2026-01-05")
  })

  test("keeps the local day just after midnight in summer", () => {
    expect(isoDate(new Date(2026, 6, 1, 0, 30))).toBe("2026-07-01")
  })
})

describe("addDays", () => {
  test("crosses into the next year", () => {
    expect(isoDate(addDays(new Date(2026, 11, 31), 1))).toBe("2027-01-01")
  })
})

describe("mondayOf", () => {
  test("goes back to Monday", () => {
    expect(isoDate(mondayOf(THURSDAY))).toBe("2026-12-14")
  })

  test("keeps a Monday", () => {
    expect(isoDate(mondayOf(new Date(2026, 11, 14)))).toBe("2026-12-14")
  })

  test("counts Sunday as the end of the week", () => {
    expect(isoDate(mondayOf(new Date(2026, 11, 20)))).toBe("2026-12-14")
  })
})

describe("daysOfWeek", () => {
  test("has seven different days when the clocks change", () => {
    const days = daysOfWeek(new Date(2026, 9, 19)).map(isoDate)
    expect(new Set(days).size).toBe(7)
    expect(days[6]).toBe("2026-10-25")
  })
})

describe("weekLabel", () => {
  test.each([
    [-7, /^Last week · /],
    [0, /^This week · /],
    [7, /^Next week · /],
    [14, /^28 Dec – /],
  ])("%i days from this Monday", (count, expected) => {
    const monday = addDays(mondayOf(THURSDAY), count)
    expect(weekLabel(monday, THURSDAY)).toMatch(expected)
  })

  test("still says next week when the clocks go forward", () => {
    const label = weekLabel(new Date(2026, 2, 30), new Date(2026, 2, 25))
    expect(label).toMatch(/^Next week · /)
  })
})
