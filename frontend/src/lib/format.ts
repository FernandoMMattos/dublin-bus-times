import type { Weekday } from "../api/profile"
import type { Stop } from "../api/stops"

export function shortTime(time: string): string {
  return time.slice(0, 5)
}

export function dayName(day: Weekday): string {
  return day.charAt(0).toUpperCase() + day.slice(1)
}

export function stopLabel(stop: Stop | null | undefined): string {
  if (!stop) return "Unknown stop"
  return stop.code ? `${stop.name} · ${stop.code}` : stop.name
}
