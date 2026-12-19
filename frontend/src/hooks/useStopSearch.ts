import { useEffect, useState } from "react"
import { searchStops, type Stop } from "./../api/stops"
const MIN_LENGTH = 2
const WAIT_MS = 300

export type StopSearch =
  | { status: "idle" | "searching" | "failed" }
  | { status: "done"; stops: Stop[] }

type Found = { query: string; stops: Stop[] | null }

export function useStopSearch(text: string): StopSearch {
  const query = text.trim()
  const [found, setFound] = useState<Found | null>(null)

  useEffect(() => {
    if (query.length < MIN_LENGTH) return
    let ignore = false
    const timer = setTimeout(async () => {
      const stops = await searchStops(query).catch(() => null)
      if (!ignore) setFound({ query, stops })
    }, WAIT_MS)
    return () => {
      ignore = true
      clearTimeout(timer)
    }
  }, [query])

  if (query.length < MIN_LENGTH) return { status: "idle" }
  if (found?.query !== query) return { status: "searching" }
  if (found.stops === null) return { status: "failed" }
  return { status: "done", stops: found.stops }
}
