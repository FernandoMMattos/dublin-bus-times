import { useSyncExternalStore } from "react"

export type Page = "week" | "trips" | "invite"

const INVITE = "#invite="

export function pageFromHash(hash: string): Page {
  if (hash.startsWith(INVITE)) return "invite"
  return hash === "#trips" ? "trips" : "week"
}

export function inviteFromHash(hash: string): string {
  return hash.startsWith(INVITE) ? hash.slice(INVITE.length) : ""
}

function currentHash(): string {
  return window.location.hash
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange)
  return () => window.removeEventListener("hashchange", onChange)
}

export function usePage(): { page: Page; invite: string } {
  const hash = useSyncExternalStore(subscribe, currentHash)
  return { page: pageFromHash(hash), invite: inviteFromHash(hash) }
}
