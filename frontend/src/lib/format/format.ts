import type { Preview } from "../../api/plans/plans"
import type { Weekday } from "../../api/profile"
import type { Outage } from "../../api/status/status"
import type { Service, Stop } from "../../api/stops"
import { addDays, isoDate, shortDate, weekdayName } from "../dates/dates"

export function shortTime(time: string): string {
  return time.slice(0, 5)
}

function clockTime(moment: Date): string {
  return moment.toLocaleTimeString("en-IE", {
    hour: "2-digit",
    minute: "2-digit",
  })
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
  const when = `${day} ${shortDate(moment)} at ${clockTime(moment)}`
  if (daysChanged === null)
    return `Last email ${when} couldn't be read. Set your week by hand.`
  if (daysChanged === 0) return `Last email ${when}: nothing changed.`
  const days = daysChanged === 1 ? "1 day" : `${daysChanged} days`
  return `Last email ${when}: ${days} changed.`
}

export function previewLabel({ start, leave_at, trip }: Preview): string {
  if (leave_at === null || trip === null)
    return `No trip gets you to work by ${shortTime(start)}`
  const departs = clockTime(new Date(trip.departs))
  return `Alarm at ${shortTime(leave_at)} for the ${trip.route} at ${departs} (${trip.journey})`
}

function dayWord(moment: Date, today: Date): string {
  if (isoDate(moment) === isoDate(today)) return "today"
  if (isoDate(moment) === isoDate(addDays(today, -1))) return "yesterday"
  return weekdayName(moment)
}

export function outageLabel({ started, ended }: Outage, now: Date): string {
  const from = new Date(started)
  const to = new Date(ended)
  const fromDay = dayWord(from, now)
  const toDay = dayWord(to, now)
  // An outage shows for a day after it ends, so it ended today or yesterday.
  const when =
    fromDay === toDay
      ? `${toDay} from ${clockTime(from)} to ${clockTime(to)}`
      : `from ${fromDay} at ${clockTime(from)} to ${toDay} at ${clockTime(to)}`
  return `The server was down ${when}. Shortcuts that ran then couldn't set your alarm, and no delay alerts were sent.`
}
