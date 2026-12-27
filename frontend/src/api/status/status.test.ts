import { afterEach, describe, expect, test, vi } from "vitest"
import { getOutage } from "./status"

const OUTAGE = {
  started: "2026-12-14T05:00:00Z",
  ended: "2026-12-14T05:40:00Z",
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

describe("getOutage", () => {
  test("gives the outage the server reports", async () => {
    serverReplies({ outage: OUTAGE })

    expect(await getOutage()).toEqual(OUTAGE)
    const [path] = vi.mocked(fetch).mock.calls[0]
    expect(path).toBe("/status")
  })

  test("gives null when there wasn't one", async () => {
    serverReplies({ outage: null })

    expect(await getOutage()).toBeNull()
  })
})
