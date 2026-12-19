import { useEffect, useState } from "react"
import { isoDate } from "../lib/dates/dates"

export function useToday(): Date {
  const [today, setToday] = useState(() => new Date())

  useEffect(() => {
    function refresh() {
      const now = new Date()
      setToday((old) => (isoDate(old) === isoDate(now) ? old : now))
    }

    document.addEventListener("visibilitychange", refresh)
    return () => document.removeEventListener("visibilitychange", refresh)
  }, [])

  return today
}
