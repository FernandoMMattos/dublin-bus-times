import { describe, expect, test } from "vitest"
import {
  dayName,
  lastEmailLabel,
  servicesLabel,
  shortTime,
  stopLabel,
} from "./format"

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

describe("lastEmailLabel", () => {
  // 10:14 in Dublin: Irish time is UTC in winter.
  const SATURDAY = "2026-12-26T10:14:00Z"

  test("says when nothing has come yet", () => {
    expect(lastEmailLabel(null, null)).toBe("No schedule email yet.")
  })

  test("says when it came and how many days changed", () => {
    expect(lastEmailLabel(SATURDAY, 2)).toBe(
      "Last email Sat 26 Dec at 10:14: 2 days changed.",
    )
  })

  test("says one day, not one days", () => {
    expect(lastEmailLabel(SATURDAY, 1)).toBe(
      "Last email Sat 26 Dec at 10:14: 1 day changed.",
    )
  })

  test("says when nothing changed", () => {
    expect(lastEmailLabel(SATURDAY, 0)).toBe(
      "Last email Sat 26 Dec at 10:14: nothing changed.",
    )
  })

  test("shows Irish summer time", () => {
    expect(lastEmailLabel("2026-07-04T09:00:00Z", 0)).toBe(
      "Last email Sat 4 Jul at 10:00: nothing changed.",
    )
  })

  test("says when it couldn't be read", () => {
    expect(lastEmailLabel(SATURDAY, null)).toBe(
      "Last email Sat 26 Dec at 10:14 couldn't be read. Set your week by hand.",
    )
  })
})
