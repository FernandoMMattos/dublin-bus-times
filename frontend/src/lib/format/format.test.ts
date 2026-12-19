import { describe, expect, test } from "vitest"
import { dayName, servicesLabel, shortTime, stopLabel } from "./format"

const STOP = { id: "X1", code: "1234", name: "Main Street", serves: [] }

describe("shortTime", () => {
  test("drops the seconds", () => {
    expect(shortTime("07:00:00")).toBe("07:00")
  })

  test("keeps a time that has none", () => {
    expect(shortTime("14:30")).toBe("14:30")
  })
})

describe("dayName", () => {
  test("starts with a capital", () => {
    expect(dayName("sunday")).toBe("Sunday")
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

describe("servicesLabel", () => {
  test("lists each route and where it's going", () => {
    const serves = [
      { route: "74", towards: "Eden Quay" },
      { route: "151", towards: "Docklands" },
    ]
    expect(servicesLabel(serves)).toBe("74 to Eden Quay · 151 to Docklands")
  })

  test("is empty for a stop with no routes", () => {
    expect(servicesLabel([])).toBe("")
  })
})
