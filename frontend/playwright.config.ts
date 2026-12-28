import { tmpdir } from "node:os"
import { resolve } from "node:path"
import { defineConfig, devices } from "@playwright/test"
import { ORIGIN } from "./e2e/helpers.ts"

// A new database for every run. Playwright loads this file again in each
// worker, and workers inherit this variable, so they all use the same file.
process.env.E2E_DB ??= resolve(tmpdir(), `bus-alarm-${Date.now()}.db`)

export default defineConfig({
  testDir: "e2e",
  // The tests share one server and one database, so they take turns.
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    ...devices["Pixel 7"],
    baseURL: ORIGIN,
    channel: "chrome",
    timezoneId: "Europe/Dublin",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: "setup.ts" },
    { name: "tests", dependencies: ["setup"] },
  ],
  webServer: {
    command: "uv run fastapi run app/main.py --port 8090",
    cwd: "../backend",
    url: `${ORIGIN}/health`,
    env: {
      DB_PATH: process.env.E2E_DB,
      FRONTEND_DIR: resolve("dist"),
      APP_ORIGIN: ORIGIN,
      OWNER_ID: "alex",
    },
  },
})
