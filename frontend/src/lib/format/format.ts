import type { Weekday } from "../../api/profile"
import type { Service, Stop } from "../../api/stops"
import { shortDate } from "../dates/dates"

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

export function lastEmailLabel(
  at: string | null,
  daysChanged: number | null,
): string {
  if (at === null) return "No schedule email yet."
  const moment = new Date(at)
  const day = moment.toLocaleDateString("en-IE", { weekday: "short" })
  const time = moment.toLocaleTimeString("en-IE", {
    hour: "2-digit",
    minute: "2-digit",
  })
  const when = `${day} ${shortDate(moment)} at ${time}`
  if (daysChanged === null)
    return `Last email ${when} couldn't be read. Set your week by hand.`
  if (daysChanged === 0) return `Last email ${when}: nothing changed.`
  const days = daysChanged === 1 ? "1 day" : `${daysChanged} days`
  return `Last email ${when}: ${days} changed.`
}
