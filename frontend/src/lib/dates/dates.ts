const WEEK_MS = 7 * 24 * 60 * 60 * 1000

export function isoDate(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, "0")
  const date = String(day.getDate()).padStart(2, "0")
  return `${day.getFullYear()}-${month}-${date}`
}

export function addDays(day: Date, count: number): Date {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() + count)
}

export function mondayOf(day: Date): Date {
  return addDays(day, -((day.getDay() + 6) % 7))
}

export function daysOfWeek(monday: Date): Date[] {
  return [0, 1, 2, 3, 4, 5, 6].map((count) => addDays(monday, count))
}

export function weekdayName(day: Date): string {
  return day.toLocaleDateString("en-IE", { weekday: "long" })
}

export function shortDate(day: Date): string {
  return day.toLocaleDateString("en-IE", { day: "numeric", month: "short" })
}

export function weekLabel(monday: Date, today: Date): string {
  const range = `${shortDate(monday)} – ${shortDate(addDays(monday, 6))}`
  const thisMonday = mondayOf(today)
  const weeksAway = Math.round(
    (monday.getTime() - thisMonday.getTime()) / WEEK_MS,
  )
  if (weeksAway === -1) return `Last week · ${range}`
  if (weeksAway === 0) return `This week · ${range}`
  if (weeksAway === 1) return `Next week · ${range}`
  return range
}
