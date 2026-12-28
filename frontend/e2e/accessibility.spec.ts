import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"
import { ALEX, backend } from "./helpers.ts"

// WCAG 2.2 AA, plus the best practices Lighthouse's score also counts.
const RULES = [
  "wcag2a",
  "wcag2aa",
  "wcag21a",
  "wcag21aa",
  "wcag22aa",
  "best-practice",
]

async function expectNoProblems(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(RULES).analyze()
  const problems = results.violations.map(
    (rule) =>
      `${rule.id}: ${rule.nodes.map((node) => node.target.join(" ")).join(", ")}`,
  )
  expect(problems).toEqual([])
}

// A recent outage, so the banner is checked too.
test.beforeAll(() => {
  backend(
    "-c",
    `import os, sqlite3
from datetime import UTC, datetime, timedelta
from app.uptime import beat, note_start
conn = sqlite3.connect(os.environ["DB_PATH"])
now = datetime.now(UTC)
beat(conn, now - timedelta(minutes=30))
note_start(conn, now)`,
  )
})

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(`${colorScheme} mode`, () => {
    // No fades, so colours are checked as they end up, not halfway.
    test.use({ colorScheme, reducedMotion: "reduce" })

    test("signed out", async ({ page }) => {
      await page.goto("/")
      await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible()
      await expectNoProblems(page)
    })

    test("invite", async ({ page }) => {
      await page.goto("/#invite=not-a-real-invite")
      await expect(
        page.getByRole("button", { name: "Create passkey" }),
      ).toBeVisible()
      await expectNoProblems(page)
    })

    test.describe("signed in", () => {
      test.use({ storageState: ALEX })

      test("week", async ({ page }) => {
        await page.goto("/#week")
        await expect(page.getByText("The server was down")).toBeVisible()
        await page.getByRole("button", { name: "Next week" }).click()
        await expect(page.getByText("Alarm at 06:25")).toBeVisible()
        await expectNoProblems(page)
      })

      test("trips, and editing a journey", async ({ page }) => {
        await page.goto("/#trips")
        await expect(page.getByText("Main Street")).toBeVisible()
        await expectNoProblems(page)

        await page.getByRole("button", { name: "Edit Bus" }).click()
        await expect(page.getByRole("button", { name: "Done" })).toBeVisible()
        await expectNoProblems(page)
      })

      test("account", async ({ page }) => {
        await page.goto("/#account")
        await expect(
          page.getByRole("heading", { name: "Invite someone" }),
        ).toBeVisible()
        await expectNoProblems(page)
      })
    })
  })
}
