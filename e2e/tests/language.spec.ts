import { expect, test } from "@playwright/test";

import { watchErrors } from "./helpers";

test("language: switching to English changes the shell and every section, and back", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/settings/appearance");
  await page.getByRole("group", { name: "Язык" }).getByRole("button", { name: "English" }).click();
  // The shell (from the root layout) and the section's own messages (its layout) both switch.
  await expect(page.getByRole("link", { name: "Agents", exact: true }).first()).toBeVisible();
  await expect(page.getByRole("group", { name: "Language" })).toBeVisible();

  // Moving between sections keeps the language: each section's messages arrive in English.
  await page.getByRole("link", { name: "Agents", exact: true }).first().click();
  await expect(page).toHaveURL(/\/agents$/);
  await expect(page.getByRole("heading", { name: "Agents", exact: true }).first()).toBeVisible();
  await page.goto("/chat");
  await expect(page.getByRole("link", { name: "Agents", exact: true }).first()).toBeVisible();

  await page.goto("/settings/appearance");
  await page.getByRole("group", { name: "Language" }).getByRole("button", { name: "Русский" }).click();
  await expect(page.getByRole("link", { name: "Агенты", exact: true }).first()).toBeVisible();
  expect(errors).toEqual([]);
});
