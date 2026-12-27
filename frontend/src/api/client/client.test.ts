import { afterEach, describe, expect, test, vi } from "vitest"
import {
  ConflictError,
  NotFoundError,
  UnauthorizedError,
  nullIfNotFound,
  request,
} from "./client"

function serverReplies(status: number, body: string | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(body, { status })),
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("request", () => {
  test("leaves signing in to the session cookie", async () => {
    serverReplies(200, "{}")
    await request("/profile")
    const [, options] = vi.mocked(fetch).mock.calls[0]
    expect(options?.headers).not.toHaveProperty("Authorization")
  })

  test("returns the reply as JSON", async () => {
    serverReplies(200, '{"name": "Sam"}')
    expect(await request("/profile")).toEqual({ name: "Sam" })
  })

  test("a 204 has no reply to read", async () => {
    serverReplies(204, null)
    expect(await request("/auth/sign-out")).toBeUndefined()
  })

  test("a 401 means we're not signed in", async () => {
    serverReplies(401, "{}")
    await expect(request("/profile")).rejects.toBeInstanceOf(UnauthorizedError)
  })

  test("a 404 means there's nothing there", async () => {
    serverReplies(404, "{}")
    await expect(request("/profile")).rejects.toBeInstanceOf(NotFoundError)
  })

  test("a 409 means it clashes with what's saved", async () => {
    serverReplies(409, '{"detail": "anna already has an account."}')
    const failed = request("/auth/invites")
    await expect(failed).rejects.toBeInstanceOf(ConflictError)
    await expect(failed).rejects.toThrow("anna already has an account.")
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
