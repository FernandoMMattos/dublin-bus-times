import { nullIfNotFound, request } from "./client"

export const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const

export type Weekday = (typeof WEEKDAYS)[number]
export type Shift = "morning" | "evening"

export type ShiftTimes = {
  default: string
  overrides: Partial<Record<Weekday, string>>
}

export type Journey = {
  label: string
  board: string
  alight: string
  minutes_to_stop: number
  minutes_from_stop: number
  buffer_minutes: number
  live: boolean
}

export type Profile = {
  name: string
  shifts: Record<Shift, ShiftTimes>
  journeys: Journey[]
  shortcuts: Partial<Record<Shift, string>>
}

export function getProfile(): Promise<Profile | null> {
  return nullIfNotFound(request<Profile>("/profile"))
}

export function saveProfile(profile: Profile): Promise<Profile> {
  return request<Profile>("/profile", {
    method: "PUT",
    body: JSON.stringify(profile),
  })
}

export function stopIds(profile: Profile): string[] {
  const ids = profile.journeys.flatMap((journey) => [
    journey.board,
    journey.alight,
  ])
  return [...new Set(ids)]
}
