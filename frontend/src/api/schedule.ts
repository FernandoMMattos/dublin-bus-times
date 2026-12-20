import { isoDate } from "../lib/dates/dates"
import { request } from "./client/client"

export type DayPlan = "morning" | "evening" | "off"
export type Days = Record<string, DayPlan>

type Schedule = { days: Days }

export async function getDays(start: Date, end: Date): Promise<Days> {
  const path = `/schedule?start=${isoDate(start)}&end=${isoDate(end)}`
  const schedule = await request<Schedule>(path)
  return schedule.days
}

export async function saveDays(days: Days): Promise<Days> {
  const schedule = await request<Schedule>("/schedule", {
    method: "PUT",
    body: JSON.stringify({ days }),
  })
  return schedule.days
}
