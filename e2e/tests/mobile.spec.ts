import { expect, test } from "@playwright/test";

import { watchErrors } from "./helpers";

const PAGES = ["/chat", "/chat/new", "/office/agents", "/tasks", "/schedules", "/approvals", "/settings", "/settings/ai", "/settings/notifications", "/settings/agents", "/settings/integrations", "/settings/appearance", "/settings/system", "/settings/audit", "/settings/costs", "/search"];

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
  await expect(page.getByPlaceholder(/Спросите или поручите работу/)).toBeVisible();
  // «Работа»: the sections as tiles, «Проекты», then the chats and tasks in one list.
  await page.getByTestId("work-tab").click();
  const sheet = page.getByTestId("work-sheet");
  await expect(sheet.getByTestId("work-list")).toBeVisible();
  await sheet.getByTestId("work-sheet-projects").click();
  await expect(page.getByTestId("projects-dialog")).toBeVisible();
  await page.getByTestId("projects-dialog").getByRole("button", { name: "Закрыть" }).click();
  await page.getByTestId("work-tab").click();
  await sheet.getByTestId("work-sections").getByRole("link", { name: "Расписание" }).click();
  await expect(page).toHaveURL(/\/schedules$/);
  // «Новое» and «Поиск» are icons in the sheet's header; what moved says where.
  await page.getByTestId("work-tab").click();
  await expect(sheet.getByRole("link", { name: "Новый чат" })).toBeVisible();
  await expect(sheet.getByTestId("work-moved")).toContainText("расписание — отдельный раздел");
  await sheet.getByTestId("work-sections").getByRole("link", { name: "Настройки" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.getByRole("link", { name: /Интеграции/ }).click();
  await expect(page).toHaveURL(/\/settings\/integrations$/);
  // Old addresses still open the same pages, now nested.
  await page.goto("/integrations");
  await expect(page).toHaveURL(/\/settings\/integrations$/);
  await page.goto("/office/schedules");
  await expect(page).toHaveURL(/\/schedules$/);
  await page.getByRole("navigation", { name: "Основная навигация" }).last().getByRole("link", { name: "Офис агентов" }).click();
  await expect(page).toHaveURL(/\/office\/agents/);
  await page.getByTestId("new-cow").click(); // «Новое»
  await expect(page).toHaveURL(/\/chat\/new$/);
  expect(errors).toEqual([]);
});
