import type { Journey } from "../../api/profile"

export const MAX_MINUTES = 120

export type JourneyForm = {
  label: string
  board: string
  alight: string
  minutes_to_stop: string
  minutes_from_stop: string
  buffer_minutes: string
  live: boolean
}

export const NEW_JOURNEY: JourneyForm = {
  label: "",
  board: "",
  alight: "",
  minutes_to_stop: "5",
  minutes_from_stop: "5",
  buffer_minutes: "0",
  live: true,
}

export function toForm(journey: Journey): JourneyForm {
  return {
    ...journey,
    minutes_to_stop: String(journey.minutes_to_stop),
    minutes_from_stop: String(journey.minutes_from_stop),
    buffer_minutes: String(journey.buffer_minutes),
  }
}

export type Checked =
  { ok: true; journey: Journey } | { ok: false; problem: string }

export function checkJourney(form: JourneyForm): Checked {
  const label = form.label.trim()
  const toStop = minutes(form.minutes_to_stop)
  const fromStop = minutes(form.minutes_from_stop)
  const spare = minutes(form.buffer_minutes)

  if (label === "") return { ok: false, problem: "Give it a name." }
  if (form.board === "")
    return { ok: false, problem: "Pick the stop you get on at." }
  if (form.alight === "")
    return { ok: false, problem: "Pick the stop you get off at." }
  if (form.board === form.alight)
    return { ok: false, problem: "Get on and off at different stops." }
  if (toStop === null || fromStop === null || spare === null) {
    return {
      ok: false,
      problem: `Minutes are whole numbers from 0 to ${MAX_MINUTES}.`,
    }
  }

  return {
    ok: true,
    journey: {
      label,
      board: form.board,
      alight: form.alight,
      minutes_to_stop: toStop,
      minutes_from_stop: fromStop,
      buffer_minutes: spare,
      live: form.live,
    },
  }
}

function minutes(text: string): number | null {
  const value = text.trim()
  if (!/^\d+$/.test(value)) return null
  const number = Number(value)
  return number <= MAX_MINUTES ? number : null
}
