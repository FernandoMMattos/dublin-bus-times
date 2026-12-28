import { readFileSync } from "node:fs"
import { type Browser, chromium, expect, test } from "@playwright/test"
import lighthouse from "lighthouse"
import { ALEX, ORIGIN } from "./helpers.ts"

// The port Lighthouse uses to drive Chrome.
const DEBUG_PORT = 9230

const PAGES = [
  { name: "signed out", path: "/", signedIn: false },
  { name: "invite", path: "/#invite=not-a-real-invite", signedIn: false },
  { name: "week", path: "/#week", signedIn: true },
  { name: "trips", path: "/#trips", signedIn: true },
  { name: "account", path: "/#account", signedIn: true },
]

// Alex's session cookie, sent with every request so Lighthouse sees what Alex sees.
function alexCookie(): string {
  const { cookies } = JSON.parse(readFileSync(ALEX, "utf8")) as {
    cookies: { name: string; value: string }[]
  }
  return cookies.map((cookie) => `${cookie.name}=${cookie.value}`).join("; ")
}

test.describe("Lighthouse", () => {
  // Performance is timed, and a busy CI machine can be slow once. A real
  // problem fails every try.
  test.describe.configure({ retries: 2, timeout: 60_000 })

  let browser: Browser
  test.beforeAll(async () => {
    browser = await chromium.launch({
      channel: "chrome",
      args: [`--remote-debugging-port=${DEBUG_PORT}`],
    })
  })
  test.afterAll(async () => {
    await browser.close()
  })

  for (const { name, path, signedIn } of PAGES) {
    test(name, async () => {
      const result = await lighthouse(`${ORIGIN}${path}`, {
        port: DEBUG_PORT,
        logLevel: "error",
        extraHeaders: signedIn ? { Cookie: alexCookie() } : {},
      })
      const scores = Object.fromEntries(
        Object.values(result!.lhr.categories).map((category) => [
          category.title,
          Math.round(category.score! * 100),
        ]),
      )
      expect(scores).toMatchObject({
        Performance: 100,
        "Best Practices": 100,
        Accessibility: 100,
        SEO: 100,
      })
    })
  }
})
