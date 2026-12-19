import type { Weekday } from "../../api/profile"
import type { Service, Stop } from "../../api/stops"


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

export function servicesLabel(serves: Service[]): string {
  return serves
    .map(({ route, towards }) => `${route} to ${towards}`)
    .join(" · ")
}
