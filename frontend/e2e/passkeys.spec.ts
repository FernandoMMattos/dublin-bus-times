import { expect, test } from "@playwright/test"
import { addPasskeyDevice, invite } from "./helpers.ts"

test("a new user makes a passkey, signs out and signs back in", async ({
  page,
}) => {
  await addPasskeyDevice(page)

  await page.goto(invite("sam"))
  await page.getByRole("button", { name: "Create passkey" }).click()
  await expect(page.getByRole("link", { name: "Account" })).toBeVisible()

  await page.getByRole("link", { name: "Account" }).click()
  await page.getByRole("button", { name: "Sign out" }).click()
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible()

  await page.getByRole("button", { name: "Sign in with passkey" }).click()
  await expect(page.getByRole("link", { name: "Account" })).toBeVisible()
})

test("an invite link works only once", async ({ page }) => {
  await addPasskeyDevice(page)
  const link = invite("kim")

  await page.goto(link)
  await page.getByRole("button", { name: "Create passkey" }).click()
  await expect(page.getByRole("link", { name: "Account" })).toBeVisible()

  await page.context().clearCookies()
  await page.goto(link)
  await page.getByRole("button", { name: "Create passkey" }).click()
  await expect(page.getByRole("alert")).toContainText(
    "expired or was already used",
  )
})
