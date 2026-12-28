import { execFileSync } from "node:child_process"
import { readdirSync } from "node:fs"
import { join } from "node:path"
import type { Page } from "@playwright/test"

export const ORIGIN = "http://localhost:8090"

// Where the setup saves Alex's signed-in browser, for the other tests to reuse.
export const ALEX = join(import.meta.dirname, ".auth", "alex.json")

const BACKEND = join(import.meta.dirname, "..", "..", "backend")
const TIMETABLE = join(import.meta.dirname, "timetable")

// Runs Python in the backend against the test database, like an admin would.
export function backend(...args: string[]): string {
  return execFileSync("uv", ["run", "python", ...args], {
    cwd: BACKEND,
    env: { ...process.env, DB_PATH: process.env.E2E_DB, APP_ORIGIN: ORIGIN },
    encoding: "utf8",
  })
}

// The one-time link a new user opens to make their passkey.
export function invite(userId: string): string {
  const output = backend("-m", "app.cli", "invite", userId)
  return output.trim().split("\n").at(-1)!.trim()
}

// Zips the made-up timetable in e2e/timetable and loads it, like the nightly
// refresh does with the real one.
export function loadTimetable(): void {
  const zip = `${process.env.E2E_DB}.zip`
  const files = readdirSync(TIMETABLE).map((name) => join(TIMETABLE, name))
  backend("-m", "zipfile", "-c", zip, ...files)
  backend("-m", "app.cli", "load-gtfs", zip)
}

// Chrome's stand-in for Face ID: it makes and uses passkeys without asking.
export async function addPasskeyDevice(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send("WebAuthn.enable")
  await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  })
}
