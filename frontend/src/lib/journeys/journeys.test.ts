import { describe, expect, test } from "vitest"
import type { Journey } from "../../api/profile"
import { NEW_JOURNEY, checkJourney, toForm, type JourneyForm } from "./journeys"

const JOURNEY: Journey = {
  label: "Bus",
  board: "A",
  alight: "B",
  minutes_to_stop: 8,
  minutes_from_stop: 3,
  buffer_minutes: 0,
  live: true,
}

const FORM: JourneyForm = toForm(JOURNEY)

function problem(changes: Partial<JourneyForm>): string | undefined {
  const checked = checkJourney({ ...FORM, ...changes })
  return checked.ok ? undefined : checked.problem
}

describe("checkJourney", () => {
  test("gives back the journey the form came from", () => {
    expect(checkJourney(FORM)).toEqual({ ok: true, journey: JOURNEY })
  })

  test("a new journey needs a name first", () => {
    expect(checkJourney(NEW_JOURNEY)).toEqual({
      ok: false,
      problem: "Give it a name.",
    })
  })

  test("trims the name and the minutes", () => {
    const checked = checkJourney({
      ...FORM,
      label: "  Luas ",
      minutes_to_stop: " 10 ",
    })
    expect(checked).toEqual({
      ok: true,
      journey: { ...JOURNEY, label: "Luas", minutes_to_stop: 10 },
    })
  })

  test("a name of only spaces is no name", () => {
    expect(problem({ label: "   " })).toBe("Give it a name.")
  })

  test("needs both stops", () => {
    expect(problem({ board: "" })).toBe("Pick the stop you get on at.")
    expect(problem({ alight: "" })).toBe("Pick the stop you get off at.")
  })

  test("needs two different stops", () => {
    expect(problem({ alight: "A" })).toBe("Get on and off at different stops.")
  })

  test.each(["", "-1", "1.5", "121", "five"])(
    "refuses %j minutes",
    (minutes) => {
      expect(problem({ buffer_minutes: minutes })).toBe(
        "Minutes are whole numbers from 0 to 120.",
      )
    },
  )

  test.each(["0", "120"])("accepts %j minutes", (minutes) => {
    expect(problem({ minutes_from_stop: minutes })).toBeUndefined()
  })
})
