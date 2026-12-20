import { describe, expect, test } from "vitest"
import { inviteFromHash, pageFromHash } from "./usePage"

describe("pageFromHash", () => {
  test("picks the page from the address", () => {
    expect(pageFromHash("#trips")).toBe("trips")
    expect(pageFromHash("#week")).toBe("week")
    expect(pageFromHash("#account")).toBe("account")
    expect(pageFromHash("")).toBe("week")
  })

  test("an invite link opens the invite page", () => {
    expect(pageFromHash("#invite=abc")).toBe("invite")
  })
})

describe("inviteFromHash", () => {
  test("reads the token from an invite link", () => {
    expect(inviteFromHash("#invite=abc-123_XY")).toBe("abc-123_XY")
  })

  test("other pages have no invite", () => {
    expect(inviteFromHash("#trips")).toBe("")
    expect(inviteFromHash("")).toBe("")
  })
})
