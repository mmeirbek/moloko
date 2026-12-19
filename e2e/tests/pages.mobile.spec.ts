import { expect, test, type Locator, type Page } from "@playwright/test";

import { api, csrf, newAgent, unique, watchErrors } from "./helpers";

// A long reply with wide code, a wide table and an unbroken link: the usual way a page widens.
const LONG = [
  "Wide content check.",
  "```python",
  `print("${"a very long line of code that must scroll inside its block ".repeat(3)}")`,
  "```",
  "| Service | Image | Port | Memory | Status | Deployed | Note |",
  "|---|---|---|---|---|---|---|",
  "| backend | moloko-backend:local | 8000 | 512 MB | healthy | 2026-12-02 23:41 | after migration |",
  "",
  `https://example.com/${"long-path-without-spaces/".repeat(6)}log.txt`,
].join("\n");

/** Nothing widens the page: a phone would scroll sideways or zoom out. */
async function expectFits(page: Page, path: string) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow, `horizontal overflow on ${path}`).toBeLessThanOrEqual(1);
}

/** iPhone zooms into a field under 16 px when it gets focus. */
async function expectNoZoomFields(page: Page, path: string) {
  const small = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("input, textarea, select")]
      .filter((el) => !["checkbox", "radio", "range", "hidden", "file"].includes((el as HTMLInputElement).type))
      .filter((el) => el.getClientRects().length > 0 && parseFloat(getComputedStyle(el).fontSize) < 16)
      .map((el) => el.getAttribute("aria-label") ?? el.getAttribute("placeholder") ?? el.id),
  );
  expect(small, `fields under 16 px on ${path}`).toEqual([]);
}

/** On screen, and a tap at its centre reaches it (nothing on top of it). */
async function expectTappable(control: Locator) {
  await expect(control).toBeInViewport({ ratio: 1 });
  const reached = await control.evaluate((el) => {
    const r = el.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return !!hit && (hit === el || el.contains(hit));
  });
  expect(reached, `${await control.getAttribute("aria-label")} is covered`).toBe(true);
}

test("phone: every page fits, fields never zoom, the main controls can be tapped", async ({ page, request }) => {
  const errors = watchErrors(page);
  const models = await api<{ id: string }[]>(request, "GET", "/models");
  const agent = await newAgent(request, { name: unique("Агент с очень длинным именем для проверки ширины"), model_config_id: models[0]!.id });
  const started = await api<{ task: { id: string } }>(request, "POST", `/agents/${agent.id}/run`, { title: unique("Узкий экран"), description: LONG });
  const title = unique("SuperLongWordWithoutSpacesThatShouldNotBreakTheLayoutOnPhones");
  const chat = await api<{ id: string }>(request, "POST", "/chats", { title });
  const sent = await request.post(`/api/v1/chats/${chat.id}/messages`, { data: { content: LONG }, headers: { "X-CSRF-Token": await csrf(request) } });
  expect(sent.ok()).toBeTruthy(); // the stream ends with the saved answer

  const pages = [
    "/chat/new",
    `/chat/${chat.id}`,
    "/tasks",
    `/tasks/${started.task.id}`,
    "/approvals",
    "/agents",
    `/agents/${agent.id}`,
    "/agents/new",
    "/schedules",
    "/search",
    "/settings",
    "/settings/ai",
    "/settings/notifications",
    "/settings/agents",
    "/settings/integrations",
    "/settings/appearance",
    "/settings/system",
    "/settings/costs",
    "/settings/audit",
  ];
  for (const path of pages) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expectFits(page, path);
    await expectNoZoomFields(page, path);
  }

  // The chat with a long answer, a persona and a model: send is on screen, not pushed off it.
  await page.goto(`/chat/${chat.id}`);
  await expect(page.getByText("Wide content check.").last()).toBeVisible();
  await expectFits(page, "the chat");
  // Phones: one line at the bottom; with text the round voice button becomes «send».
  await page.getByPlaceholder("Спросить moloko").fill("Набрано");
  await expectTappable(page.getByRole("button", { name: "Отправить" }).first());
  // Files and the model live in the «+» menu.
  await expectTappable(page.getByTestId("composer-plus"));
  await page.getByTestId("composer-plus").click();
  const menu = page.getByTestId("composer-menu");
  await expectTappable(menu.getByRole("combobox", { name: "Модель" }));
  await page.keyboard.press("Escape");
  await expect(menu).not.toBeVisible();
  const nav = page.getByRole("navigation", { name: "Основная навигация" }).last();
  await expectTappable(page.getByTestId("work-tab"));
  await expectTappable(nav.getByRole("link", { name: "Агенты" }));
  // The agents chip sits in the top bar; its panel is a sheet that closes with its own button.
  await expectTappable(page.getByTestId("agents-chip"));
  await page.getByTestId("agents-chip").click();
  await expectTappable(page.getByTestId("agents-panel-close"));
  await page.getByTestId("agents-panel-close").click();
  await expect(page.getByTestId("agents-panel")).not.toBeVisible();

  // «Работа» closes with its own button.
  await page.getByTestId("work-tab").click();
  const sheet = page.getByTestId("work-sheet");
  await expect(sheet).toBeVisible();
  await expectTappable(sheet.getByTestId("work-sheet-close"));
  await expectTappable(sheet.getByTestId("work-sheet-new"));
  await expectTappable(sheet.getByTestId("work-sheet-search"));
  await sheet.getByTestId("work-sheet-close").click();
  await expect(sheet).not.toBeVisible();

  // A question dialog is a sheet that fits the screen; cancelling leaves the chat in place.
  await page.getByTestId("work-tab").click();
  await sheet.getByRole("button", { name: `Действия: ${title}` }).click();
  await page.getByRole("menuitem", { name: "Удалить" }).click();
  const confirm = page.getByTestId("confirm-dialog");
  await expect(confirm).toBeInViewport({ ratio: 1 });
  await confirm.getByRole("button", { name: "Отмена" }).click();
  await expect(confirm).not.toBeVisible();
  expect(errors).toEqual([]);
});
