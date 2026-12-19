import { describe, expect, test } from "vitest"
import { shiftSummary, shortTime, stopLabel } from "./format"

const STOP = { id: "X1", code: "1234", name: "Main Street", serves: [] }

describe("shortTime", () => {
  test("drops the seconds", () => {
    expect(shortTime("07:00:00")).toBe("07:00")
  })

  test("keeps a time that has none", () => {
    expect(shortTime("14:30")).toBe("14:30")
  })
})

describe("shiftSummary", () => {
  test("shows the usual time alone", () => {
    expect(shiftSummary({ default: "14:00:00", overrides: {} })).toBe("14:00")
  })

  test("lists the other days in week order", () => {
    const times = {
      default: "07:00:00",
      overrides: { sunday: "08:00:00", monday: "06:30:00" },
    }
    expect(shiftSummary(times)).toBe("07:00 · Mon 06:30 · Sun 08:00")
  })
})

describe("stopLabel", () => {
  test("shows the name and the code", () => {
    expect(stopLabel(STOP)).toBe("Main Street · 1234")
  })

  test("leaves out a missing code", () => {
    expect(stopLabel({ ...STOP, code: "" })).toBe("Main Street")
  })

  test("says when a stop is gone from the timetables", () => {
    expect(stopLabel(null)).toBe("Unknown stop")
  })
})
