import { afterEach, describe, expect, test, vi } from "vitest"
import { getPreviews } from "./plans"

const MONDAY = {
  day: "2026-12-14",
  slot: "morning",
  start: "07:00:00",
  leave_at: "06:25:00",
  trip: {
    journey: "Bus",
    route: "39A",
    headsign: "Ongar",
    departs: "2026-12-14T06:30:00Z",
    arrives: "2026-12-14T06:52:00Z",
  },
}

function serverReplies(body: object) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status: 200 })),
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("getPreviews", () => {
  test("asks for the week and keys the answer by day", async () => {
    serverReplies([MONDAY])

    const previews = await getPreviews(
      new Date(2026, 11, 14),
      new Date(2026, 11, 20),
    )

    expect(previews).toEqual({ "2026-12-14": MONDAY })
    const [path] = vi.mocked(fetch).mock.calls[0]
    expect(path).toBe("/plans?start=2026-12-14&end=2026-12-20")
  })
})
