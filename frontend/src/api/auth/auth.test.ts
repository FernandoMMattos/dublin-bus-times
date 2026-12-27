import { afterEach, describe, expect, test, vi } from "vitest"
import {
  acceptInvite,
  makeInvite,
  deleteAccount,
  getMe,
  makeShortcutKey,
  passkeyErrorMessage,
  passkeysSupported,
  saveName,
  signInWithPasskey,
} from "./auth"

// Stands in for the browser's passkey support. The real one needs a phone.
class FakeCredential {
  static parseCreationOptionsFromJSON = (json: object) => ({ parsed: json })
  static parseRequestOptionsFromJSON = (json: object) => ({ parsed: json })
  toJSON() {
    return { id: "passkey-1" }
  }
}

function phoneWithPasskeys() {
  vi.stubGlobal("PublicKeyCredential", FakeCredential)
  vi.stubGlobal("navigator", {
    credentials: {
      create: vi.fn(async () => new FakeCredential()),
      get: vi.fn(async () => new FakeCredential()),
    },
  })
}

function serverRepliesInTurn(...replies: [number, object | null][]) {
  const fetchMock = vi.fn()
  for (const [status, body] of replies) {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(body), { status }),
    )
  }
  vi.stubGlobal("fetch", fetchMock)
}

function sent(call: number) {
  const [path, options] = vi.mocked(fetch).mock.calls[call]
  return { path, body: JSON.parse(String(options?.body ?? "null")) }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("getMe", () => {
  test("says who's signed in", async () => {
    serverRepliesInTurn([200, { user: "anna", name: null }])
    expect(await getMe()).toEqual({ user: "anna", name: null })
    expect(sent(0).path).toBe("/auth/session")
  })

  test("null means nobody is", async () => {
    serverRepliesInTurn([200, null])
    expect(await getMe()).toBe(null)
  })
})

describe("acceptInvite", () => {
  test("asks the phone for a new passkey and sends it with the invite", async () => {
    phoneWithPasskeys()
    serverRepliesInTurn(
      [200, { challenge_id: "c1", options: { challenge: "abc" } }],
      [200, { user: "anna", name: null }],
    )

    expect(await acceptInvite("inv")).toEqual({ user: "anna", name: null })

    expect(sent(0)).toEqual({
      path: "/auth/register/options",
      body: { invite: "inv" },
    })
    expect(navigator.credentials.create).toHaveBeenCalledWith({
      publicKey: { parsed: { challenge: "abc" } },
    })
    expect(sent(1)).toEqual({
      path: "/auth/register",
      body: {
        invite: "inv",
        challenge_id: "c1",
        credential: { id: "passkey-1" },
      },
    })
  })

  test("cancelling Face ID sends nothing more", async () => {
    phoneWithPasskeys()
    vi.mocked(navigator.credentials.create).mockRejectedValue(
      new DOMException("cancelled", "NotAllowedError"),
    )
    serverRepliesInTurn([
      200,
      { challenge_id: "c1", options: { challenge: "abc" } },
    ])

    await expect(acceptInvite("inv")).rejects.toThrow("cancelled")
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  test("a used invite carries the server's message", async () => {
    serverRepliesInTurn([400, { detail: "This invite link has expired." }])
    await expect(acceptInvite("inv")).rejects.toThrow("expired")
  })
})

describe("signInWithPasskey", () => {
  test("has the phone sign the challenge and sends it back", async () => {
    phoneWithPasskeys()
    serverRepliesInTurn(
      [200, { challenge_id: "c2", options: { challenge: "xyz" } }],
      [200, { user: "anna", name: null }],
    )

    expect(await signInWithPasskey()).toEqual({ user: "anna", name: null })

    expect(sent(0).path).toBe("/auth/sign-in/options")
    expect(navigator.credentials.get).toHaveBeenCalledWith({
      publicKey: { parsed: { challenge: "xyz" } },
    })
    expect(sent(1)).toEqual({
      path: "/auth/sign-in",
      body: { challenge_id: "c2", credential: { id: "passkey-1" } },
    })
  })

  test("refuses when the phone gives no passkey back", async () => {
    phoneWithPasskeys()
    vi.mocked(navigator.credentials.get).mockResolvedValue(null)
    serverRepliesInTurn([200, { challenge_id: "c2", options: {} }])

    await expect(signInWithPasskey()).rejects.toThrow("No passkey")
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})

describe("passkeysSupported", () => {
  test("needs passkeys and their JSON helpers", () => {
    vi.stubGlobal("PublicKeyCredential", undefined)
    expect(passkeysSupported()).toBe(false)
    // Passkeys without the helpers: Safari before 18.4, Chrome before 129.
    vi.stubGlobal("PublicKeyCredential", class OlderBrowser {})
    expect(passkeysSupported()).toBe(false)
    vi.stubGlobal("PublicKeyCredential", FakeCredential)
    expect(passkeysSupported()).toBe(true)
  })
})

describe("passkeyErrorMessage", () => {
  test("cancelling is explained", () => {
    const error = new DOMException("", "NotAllowedError")
    expect(passkeyErrorMessage(error)).toMatch("cancelled")
  })

  test("a second passkey on the same device points to signing in", () => {
    const error = new DOMException("", "InvalidStateError")
    expect(passkeyErrorMessage(error)).toMatch("Sign in")
  })

  test("no connection is explained", () => {
    const error = new TypeError("Failed to fetch")
    expect(passkeyErrorMessage(error)).toMatch("Couldn't reach the server")
  })

  test("the server's message is shown as it is", () => {
    const error = new Error("That passkey didn't work. Try again.")
    expect(passkeyErrorMessage(error)).toBe(
      "That passkey didn't work. Try again.",
    )
  })
})

describe("makeInvite", () => {
  const INVITE = { user_id: "anna", link: "https://example.net/#invite=abc" }

  test("asks for a link for someone new", async () => {
    serverRepliesInTurn([200, INVITE])

    expect(await makeInvite("anna")).toEqual(INVITE)
    expect(sent(0)).toEqual({
      path: "/auth/invites",
      body: { user_id: "anna", new_phone: false },
    })
    expect(vi.mocked(fetch).mock.calls[0][1]?.method).toBe("POST")
  })

  test("says when the link is for a new phone", async () => {
    serverRepliesInTurn([200, INVITE])

    await makeInvite("anna", true)
    expect(sent(0).body).toEqual({ user_id: "anna", new_phone: true })
  })
})

describe("makeShortcutKey", () => {
  test("asks the server for a new key", async () => {
    serverRepliesInTurn([200, { key: "new-key" }])

    expect(await makeShortcutKey()).toBe("new-key")
    const [path, options] = vi.mocked(fetch).mock.calls[0]
    expect(path).toBe("/auth/shortcut-key")
    expect(options?.method).toBe("POST")
  })
})

describe("saveName", () => {
  test("sends the name and gets back who's signed in", async () => {
    serverRepliesInTurn([200, { user: "anna", name: "Anna" }])

    expect(await saveName("Anna")).toEqual({ user: "anna", name: "Anna" })
    expect(sent(0)).toEqual({ path: "/auth/me/name", body: { name: "Anna" } })
    expect(vi.mocked(fetch).mock.calls[0][1]?.method).toBe("PUT")
  })
})

describe("deleteAccount", () => {
  test("deletes the signed-in account", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(null, { status: 204 })),
    )

    await deleteAccount()
    const [path, options] = vi.mocked(fetch).mock.calls[0]
    expect(path).toBe("/auth/me")
    expect(options?.method).toBe("DELETE")
  })
})
