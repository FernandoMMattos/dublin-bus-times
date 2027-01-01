import { afterEach, describe, expect, test, vi } from "vitest"
import { getAddressStatus, makeAddress } from "./inbound"

function serverReplies(status: number, body: object) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  )
}

function sent() {
  const [path, options] = vi.mocked(fetch).mock.calls[0]
  return { path, method: options?.method ?? "GET" }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("getAddressStatus", () => {
  test("gives what has come to my address", async () => {
    const status = {
      has_address: true,
      gmail_link: "https://mail-settings.google.com/mail/vf-abc",
      last_email_at: "2026-12-26T10:14:00Z",
      days_changed: 2,
    }
    serverReplies(200, status)

    expect(await getAddressStatus()).toEqual(status)
    expect(sent()).toEqual({ path: "/inbound/address", method: "GET" })
  })
})

describe("makeAddress", () => {
  test("asks the server for a new address", async () => {
    serverReplies(200, { address: "base+00ff@example.net" })

    expect(await makeAddress()).toBe("base+00ff@example.net")
    expect(sent()).toEqual({ path: "/inbound/address", method: "POST" })
  })

  test("says so when the server isn't set up", async () => {
    serverReplies(503, {
      detail: "Schedule emails aren't set up on this server yet.",
    })
    await expect(makeAddress()).rejects.toThrow("aren't set up")
  })
})
