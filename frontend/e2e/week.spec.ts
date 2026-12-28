import { expect, test } from "@playwright/test"
import { ALEX } from "./helpers.ts"

test.use({ storageState: ALEX })

test("a saved day is still there after a reload", async ({ page }) => {
  await page.goto("/#week")
  await page.getByRole("button", { name: "Next week" }).click()
  const tuesday = page.getByRole("radiogroup", { name: "Tuesday" })

  await tuesday.getByText("Evening").click()
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Saved!")).toBeVisible()

  await page.reload()
  await page.getByRole("button", { name: "Next week" }).click()
  await expect(tuesday.getByRole("radio", { name: "Evening" })).toBeChecked()
  await expect(
    page.getByText("Alarm at 13:10 for the 1 at 13:15 (Bus)"),
  ).toBeVisible()
})
