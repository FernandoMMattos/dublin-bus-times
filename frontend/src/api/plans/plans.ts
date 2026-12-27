import { isoDate } from "../../lib/dates/dates"
import { request } from "../client/client"

export type Trip = {
  journey: string
  route: string
  headsign: string
  departs: string
  arrives: string
}

export type Preview = {
  day: string
  slot: "morning" | "evening"
  start: string
  leave_at: string | null
  trip: Trip | null
}

export type Previews = Record<string, Preview>

export async function getPreviews(start: Date, end: Date): Promise<Previews> {
  const path = `/plans?start=${isoDate(start)}&end=${isoDate(end)}`
  const previews = await request<Preview[]>(path)
  return Object.fromEntries(previews.map((preview) => [preview.day, preview]))
}
