import { expect, test } from "@playwright/test";

import { watchErrors } from "./helpers";

const PAGES = ["/chat", "/chat/new", "/chats", "/projects", "/memory", "/agents", "/tasks", "/schedules", "/approvals", "/settings", "/settings/ai", "/settings/notifications", "/settings/agents", "/settings/integrations", "/settings/appearance", "/settings/system", "/settings/audit", "/settings/costs", "/search"];

test("phone: every section fits the screen and the bottom bar works", async ({ page }) => {
  const errors = watchErrors(page);
  for (const path of PAGES) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    // clientWidth, not innerWidth: a phone browser zooms out to fit wide content, so innerWidth grows with it.
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow on ${path}`).toBeLessThanOrEqual(1);
  }
  // The first screen is the message box.
  await page.goto("/");
  await expect(page.getByPlaceholder("Спросить moloko")).toBeVisible();
  // The menu opens the left bar as a drawer: the places, «Настройки», then the chats and tasks.
  await page.getByTestId("menu-open").click();
  const drawer = page.getByTestId("drawer");
  await expect(drawer.getByTestId("work-list")).toBeVisible();
  await drawer.getByTestId("drawer-places").getByRole("link", { name: "Проекты" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(drawer).not.toBeVisible();
  await page.getByTestId("menu-open").click();
  await drawer.getByTestId("drawer-places").getByRole("link", { name: "Память" }).click();
  await expect(page).toHaveURL(/\/memory$/);
  await expect(page.getByTestId("memory-page")).toBeVisible();
  await page.getByTestId("menu-open").click();
  await drawer.getByTestId("drawer-settings").click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.getByRole("link", { name: /Интеграции/ }).click();
  await expect(page).toHaveURL(/\/settings\/integrations$/);
  // Old addresses still open the same pages, now nested.
  await page.goto("/integrations");
  await expect(page).toHaveURL(/\/settings\/integrations$/);
  await page.goto("/office/schedules");
  await expect(page).toHaveURL(/\/schedules$/);
  await page.goto("/settings/memory");
  await expect(page).toHaveURL(/\/memory$/);
  // The bottom bar: a new chat, the schedule, search.
  const tabs = page.getByTestId("phone-tabs");
  await expect(tabs.getByRole("link")).toHaveCount(3);
  await tabs.getByRole("link", { name: "Расписание" }).click();
  await expect(page).toHaveURL(/\/schedules$/);
  await tabs.getByRole("link", { name: "Поиск" }).click();
  await expect(page).toHaveURL(/\/search$/);
  await page.getByTestId("new-work").click(); // «Новый чат»
  await expect(page).toHaveURL(/\/chat\/new$/);
  expect(errors).toEqual([]);
});
