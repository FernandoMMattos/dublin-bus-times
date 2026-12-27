import { describe, expect, test } from "vitest"
import {
  dayName,
  lastEmailLabel,
  outageLabel,
  previewLabel,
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

describe("previewLabel", () => {
  const MONDAY = {
    day: "2026-12-14",
    slot: "morning" as const,
    start: "07:00:00",
    leave_at: "06:25:00",
    trip: {
      journey: "Bus",
      route: "39A",
      headsign: "Ongar",
      departs: "2026-12-14T06:30:00Z",
      arrives: "2026-12-14T06:52:00Z",
    },
  }

  test("says when the alarm rings and for which trip", () => {
    expect(previewLabel(MONDAY)).toBe(
      "Alarm at 06:25 for the 39A at 06:30 (Bus)",
    )
  })

  test("shows the trip in Irish summer time", () => {
    // 05:30 UTC is 06:30 in Dublin in July.
    const july = {
      ...MONDAY,
      trip: { ...MONDAY.trip, departs: "2026-07-06T05:30:00Z" },
    }
    expect(previewLabel(july)).toMatch(/at 06:30 \(Bus\)$/)
  })

  test("says when no trip gets you in", () => {
    const evening = { ...MONDAY, start: "14:00:00", leave_at: null, trip: null }
    expect(previewLabel(evening)).toBe("No trip gets you to work by 14:00")
  })
})

describe("outageLabel", () => {
  // Monday 09:00 in Dublin: Irish time is UTC in winter.
  const NOW = new Date("2026-12-14T09:00:00Z")
  const AFTER =
    "Shortcuts that ran then couldn't set your alarm, and no delay alerts were sent."

  test("says when it was down today", () => {
    const outage = {
      started: "2026-12-14T05:00:00Z",
      ended: "2026-12-14T05:40:00Z",
    }

    expect(outageLabel(outage, NOW)).toBe(
      `The server was down today from 05:00 to 05:40. ${AFTER}`,
    )
  })

  test("says yesterday for yesterday", () => {
    const outage = {
      started: "2026-12-13T21:00:00Z",
      ended: "2026-12-13T22:15:00Z",
    }

    expect(outageLabel(outage, NOW)).toBe(
      `The server was down yesterday from 21:00 to 22:15. ${AFTER}`,
    )
  })

  test("names both days when it went over midnight", () => {
    const outage = {
      started: "2026-12-13T23:50:00Z",
      ended: "2026-12-14T00:30:00Z",
    }

    expect(outageLabel(outage, NOW)).toBe(
      `The server was down from yesterday at 23:50 to today at 00:30. ${AFTER}`,
    )
  })

  test("names the weekday when it started days ago", () => {
    const outage = {
      started: "2026-12-11T10:00:00Z",
      ended: "2026-12-14T08:00:00Z",
    }

    expect(outageLabel(outage, NOW)).toBe(
      `The server was down from Friday at 10:00 to today at 08:00. ${AFTER}`,
    )
  })

  test("uses Irish summer time", () => {
    const summer = new Date("2026-07-06T09:00:00Z")
    const outage = {
      started: "2026-07-06T04:00:00Z",
      ended: "2026-07-06T04:30:00Z",
    }

    expect(outageLabel(outage, summer)).toBe(
      `The server was down today from 05:00 to 05:30. ${AFTER}`,
    )
  })
})
