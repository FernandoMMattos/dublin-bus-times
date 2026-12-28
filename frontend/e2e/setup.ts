import { expect, test as setup } from "@playwright/test"
import { ALEX, addPasskeyDevice, invite, loadTimetable } from "./helpers.ts"

setup("Alex joins, adds a journey and plans next Monday", async ({ page }) => {
  loadTimetable()
  await addPasskeyDevice(page)

  await page.goto(invite("alex"))
  await page.getByRole("button", { name: "Create passkey" }).click()
  await expect(page.getByRole("link", { name: "Account" })).toBeVisible()

  await page.getByRole("link", { name: "Trips" }).click()
  await page.getByRole("button", { name: "Set up my trips" }).click()
  await page.getByRole("textbox", { name: "Name" }).fill("Bus")
  await page.getByRole("searchbox", { name: "Get on at" }).fill("Main")
  await page.getByRole("button", { name: /Main Street/ }).click()
  await page.getByRole("searchbox", { name: "Get off at" }).fill("Harbour")
  await page.getByRole("button", { name: /Harbour Square/ }).click()
  await page.getByRole("button", { name: "Done" }).click()
  await page.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Saved!")).toBeVisible()

  // Load again now that Alex's stops are known, so their buses are saved too.
  loadTimetable()

  await page.getByRole("link", { name: "Week" }).click()
  await page.getByRole("button", { name: "Next week" }).click()
  await page
    .getByRole("radiogroup", { name: "Monday" })
    .getByText("Morning")
    .click()
  await page.getByRole("button", { name: "Save" }).click()
  await expect(
    page.getByText("Alarm at 06:25 for the 1 at 06:30 (Bus)"),
  ).toBeVisible()

  await page.context().storageState({ path: ALEX })
})
