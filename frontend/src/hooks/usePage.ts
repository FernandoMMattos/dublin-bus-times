import { useSyncExternalStore } from "react"

export type Page = "week" | "trips"

function currentPage(): Page {
  return window.location.hash === "#trips" ? "trips" : "week"
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange)
  return () => window.removeEventListener("hashchange", onChange)
}

export function usePage(): Page {
  return useSyncExternalStore(subscribe, currentPage)
}
