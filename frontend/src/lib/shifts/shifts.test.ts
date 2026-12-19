import { describe, expect, test } from "vitest"
import type { Profile, ShiftTimes } from "../../api/profile"
import { allTimesSet, setOverride, tidyProfile } from "../shifts/shifts"

const MORNING: ShiftTimes = { default: "07:00", overrides: { sunday: "08:00" } }

const PROFILE: Profile = {
  name: "Sam",
  shifts: {
    morning: MORNING,
    evening: { default: "14:00", overrides: {} },
  },
  journeys: [],
  shortcuts: { morning: "Bus alarm" },
}

describe("setOverride", () => {
  test("adds a day in week order", () => {
    const times = setOverride(MORNING, "monday", "06:30")
    expect(Object.keys(times.overrides)).toEqual(["monday", "sunday"])
  })

  test("changes a day", () => {
    expect(setOverride(MORNING, "sunday", "09:00").overrides).toEqual({
      sunday: "09:00",
    })
  })

  test("removes a day", () => {
    expect(setOverride(MORNING, "sunday", undefined).overrides).toEqual({})
  })

  test("keeps a cleared time so the box stays on screen", () => {
    expect(setOverride(MORNING, "sunday", "").overrides).toEqual({
      sunday: "",
    })
  })

  test("leaves the usual time alone", () => {
    expect(setOverride(MORNING, "monday", "06:30").default).toBe("07:00")
  })

  test("adding and removing a day gives back the same JSON", () => {
    const added = setOverride(MORNING, "monday", "06:30")
    const removed = setOverride(added, "monday", undefined)
    expect(JSON.stringify(removed)).toBe(JSON.stringify(MORNING))
  })
})

describe("tidyProfile", () => {
  const fromServer: Profile = {
    ...PROFILE,
    shifts: {
      morning: {
        default: "07:00:00",
        overrides: { sunday: "08:00:00", monday: "06:30:00" },
      },
      evening: { default: "14:00:00", overrides: {} },
    },
  }

  test("drops the seconds", () => {
    const tidy = tidyProfile(fromServer)
    expect(tidy.shifts.morning.default).toBe("07:00")
    expect(tidy.shifts.evening.default).toBe("14:00")
    expect(tidy.shifts.morning.overrides.sunday).toBe("08:00")
  })

  test("puts the days in week order", () => {
    const tidy = tidyProfile(fromServer)
    expect(Object.keys(tidy.shifts.morning.overrides)).toEqual([
      "monday",
      "sunday",
    ])
  })

  test("keeps the rest of the profile", () => {
    const tidy = tidyProfile(fromServer)
    expect(tidy.name).toBe("Sam")
    expect(tidy.shortcuts).toEqual({ morning: "Bus alarm" })
  })
})

describe("allTimesSet", () => {
  test("is true when every box has a time", () => {
    expect(allTimesSet(PROFILE)).toBe(true)
  })

  test("is false when the usual time is cleared", () => {
    const evening = { default: "", overrides: {} }
    expect(
      allTimesSet({ ...PROFILE, shifts: { ...PROFILE.shifts, evening } }),
    ).toBe(false)
  })

  test("is false when a day's time is cleared", () => {
    const morning = setOverride(MORNING, "sunday", "")
    expect(
      allTimesSet({ ...PROFILE, shifts: { ...PROFILE.shifts, morning } }),
    ).toBe(false)
  })
})
