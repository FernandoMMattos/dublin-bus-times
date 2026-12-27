import { describe, expect, test } from "vitest"
import { userIdFrom } from "./users"

describe("userIdFrom", () => {
  test("drops spaces at the ends and capitals", () => {
    expect(userIdFrom("  Anna ")).toBe("anna")
  })

  test.each(["anna-2", "a".repeat(30)])("keeps %s", (typed) => {
    expect(userIdFrom(typed)).toBe(typed)
  })

  test.each(["", "anna smith", "anna!", "anna_b", "seán", "a".repeat(31)])(
    "refuses %j",
    (typed) => {
      expect(userIdFrom(typed)).toBe(null)
    },
  )
})
