import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import {
  NotFoundError,
  UnauthorizedError,
  nullIfNotFound,
  request,
} from "./client"

function serverReplies(status: number, body: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(body, { status })),
  )
}

beforeEach(() => {
  vi.stubGlobal("localStorage", { getItem: () => "test-token" })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("request", () => {
  test("sends the token", async () => {
    serverReplies(200, "{}")
    await request("/profile")
    expect(fetch).toHaveBeenCalledWith(
      "/profile",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer test-token",
        }),
      }),
    )
  })

  test("returns the reply as JSON", async () => {
    serverReplies(200, '{"name": "Sam"}')
    expect(await request("/profile")).toEqual({ name: "Sam" })
  })

  test("a 401 means the token didn't work", async () => {
    serverReplies(401, "{}")
    await expect(request("/profile")).rejects.toBeInstanceOf(UnauthorizedError)
  })

  test("a 404 means there's nothing there", async () => {
    serverReplies(404, "{}")
    await expect(request("/profile")).rejects.toBeInstanceOf(NotFoundError)
  })

  test("other errors carry the server's message", async () => {
    serverReplies(422, '{"detail": "unknown stops: X1"}')
    await expect(request("/profile")).rejects.toThrow("unknown stops: X1")
  })

  test("a list of validation errors gets a plain message", async () => {
    serverReplies(422, '{"detail": [{"msg": "too long"}]}')
    await expect(request("/profile")).rejects.toThrow("server error 422")
  })

  test("a reply that isn't JSON gets a plain message", async () => {
    serverReplies(500, "Internal Server Error")
    await expect(request("/profile")).rejects.toThrow("server error 500")
  })
})

describe("nullIfNotFound", () => {
  test("turns not found into null", async () => {
    expect(await nullIfNotFound(Promise.reject(new NotFoundError()))).toBe(null)
  })

  test("lets other errors through", async () => {
    const failed = nullIfNotFound(Promise.reject(new UnauthorizedError()))
    await expect(failed).rejects.toBeInstanceOf(UnauthorizedError)
  })
})
