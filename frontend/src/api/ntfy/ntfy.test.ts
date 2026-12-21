import { afterEach, describe, expect, test, vi } from "vitest"
import { getTopic, makeTopic, sendTestAlert } from "./ntfy"

function serverReplies(status: number, body: object | null) {
  const json = body === null ? null : JSON.stringify(body)
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(json, { status })),
  )
}

function sent() {
  const [path, options] = vi.mocked(fetch).mock.calls[0]
  return { path, method: options?.method ?? "GET" }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("getTopic", () => {
  test("gives my topic", async () => {
    serverReplies(200, { topic: "bus-alarm-abc" })

    expect(await getTopic()).toBe("bus-alarm-abc")
    expect(sent()).toEqual({ path: "/ntfy/topic", method: "GET" })
  })

  test("is null before notifications are turned on", async () => {
    serverReplies(200, { topic: null })
    expect(await getTopic()).toBe(null)
  })
})

describe("makeTopic", () => {
  test("asks the server for a new topic", async () => {
    serverReplies(200, { topic: "bus-alarm-new" })

    expect(await makeTopic()).toBe("bus-alarm-new")
    expect(sent()).toEqual({ path: "/ntfy/topic", method: "POST" })
  })
})

describe("sendTestAlert", () => {
  test("asks the server to send one", async () => {
    serverReplies(204, null)

    await sendTestAlert()
    expect(sent()).toEqual({ path: "/ntfy/test", method: "POST" })
  })

  test("says so when ntfy is down", async () => {
    serverReplies(502, { detail: "Couldn't reach ntfy. Try again." })
    await expect(sendTestAlert()).rejects.toThrow("Couldn't reach ntfy")
  })
})
