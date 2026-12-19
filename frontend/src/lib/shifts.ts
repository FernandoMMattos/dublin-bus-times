import type { Profile } from "./../api/profile"
import { WEEKDAYS, type ShiftTimes, type Weekday } from "../api/profile"
import { shortTime } from "./format"

type Overrides = ShiftTimes["overrides"]

function overridesFrom(
  startOn: (day: Weekday) => string | undefined,
): Overrides {
  const overrides: Overrides = {}
  for (const day of WEEKDAYS) {
    const start = startOn(day)
    if (start !== undefined) overrides[day] = start
  }
  return overrides
}

export function setOverride(
  times: ShiftTimes,
  day: Weekday,
  start: string | undefined,
): ShiftTimes {
  const overrides = overridesFrom((other) =>
    other === day ? start : times.overrides[other],
  )
  return { ...times, overrides }
}

export function tidyProfile(profile: Profile): Profile {
  return {
    ...profile,
    shifts: {
      morning: tidyTimes(profile.shifts.morning),
      evening: tidyTimes(profile.shifts.evening),
    },
  }
}

function tidyTimes(times: ShiftTimes): ShiftTimes {
  const overrides = overridesFrom((day) => {
    const start = times.overrides[day]
    return start === undefined ? undefined : shortTime(start)
  })
  return { default: shortTime(times.default), overrides }
}

export function allTimesSet(profile: Profile): boolean {
  return Object.values(profile.shifts).every(
    (times) =>
      times.default !== "" &&
      Object.values(times.overrides).every((start) => start !== ""),
  )
}
