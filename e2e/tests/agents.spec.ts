import { expect, test } from "@playwright/test";

import { api, cliAgent, unique, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("agents: the two agents, give one a task, pause/resume, its tasks on the tasks page; old addresses lead here", async ({ page, request }) => {
  const errors = watchErrors(page);
  const claude = await cliAgent(request, "claude_code");
  await page.goto("/agents");
  const cards = page.locator("[data-agent-id]");
  await expect(cards).toHaveCount(2);
  const card = page.locator(`[data-agent-id="${claude.id}"]`);
  await expect(card.getByRole("heading", { name: "Claude Code" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Codex" })).toBeVisible();
  // Neither CLI is signed in on the E2E stack: each card says where to connect it.
  await expect(card.getByRole("link", { name: "Настройках → ИИ-модели" })).toHaveAttribute("href", "/settings/ai");

  const title = unique("Заметка");
  await card.getByLabel("Дайте задачу…").fill(`${title} [[mock:sleep:8]]`);
  await card.getByRole("button", { name: "Запустить" }).click();
  await card.getByRole("button", { name: "Пауза" }).click();
  await card.getByRole("button", { name: "Продолжить" }).click();
  await expect(card.getByRole("link", { name: new RegExp(title) }).last()).toBeVisible();
  const done = async () => {
    const page_ = await api<{ items: Task[] }>(request, "GET", `/tasks?status=all&agent_id=${claude.id}&limit=5`);
    return page_.items[0]?.status;
  };
  await expect.poll(done, { timeout: 60_000 }).toBe("completed");
  // Its tasks are on the one tasks page, filtered to this agent.
  await card.getByTestId("agent-tasks-link").click();
  await page.waitForURL(new RegExp(`/tasks\\?agent=${claude.id}$`));
  await expect(page.getByTestId("tasks-agent")).toHaveValue(claude.id);
  await expect(page.getByTestId("page").locator("li").filter({ hasText: title }).getByText("Готово")).toBeVisible();

  // The old per-agent page and the office lead to the agents.
  await page.goto(`/agents/${claude.id}`);
  await page.waitForURL(/\/agents$/);
  await page.goto("/office/agents");
  await page.waitForURL(/\/agents$/);
  await page.goto("/office/subagents");
  await page.waitForURL(/\/agents$/);
  expect(errors).toEqual([]);
});

test("chat hand-off to a busy Claude Code: the line says it waits in line, then the work runs", async ({ page, request }) => {
  const errors = watchErrors(page);
  const claude = await cliAgent(request);
  await api(request, "POST", `/agents/${claude.id}/run`, { title: unique("Busy"), description: "[[mock:sleep:5]]" });
  await page.goto("/chat/new");
  const input = page.getByPlaceholder("Спросить moloko");
  const title = unique("Wait a bit");
  await input.fill(`${title} [[mock:work]]`);
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const line = page.getByTestId("handoff-line");
  await expect(line).toContainText(`Передаю Claude Code: ${title}`, { timeout: 30_000 });
  await expect(line.getByTestId("handoff-status")).toHaveText("В очереди");
  // Once Claude Code is free the same line follows the work to its end.
  await expect(line.getByTestId("handoff-status")).toHaveText("Готово", { timeout: 90_000 });
  expect(errors).toEqual([]);
});

test("chat hand-off: work from the chat goes to Claude Code and its answer comes back", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/chat/new");
  const input = page.getByPlaceholder("Спросить moloko");
  await input.fill("Plan a trip [[mock:work]]");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const line = page.getByTestId("handoff-line");
  await expect(line).toContainText("Передаю Claude Code: Plan a trip", { timeout: 30_000 });
  await expect(page.getByRole("log", { name: "Сообщения" }).getByText(/Echo:/).first()).toBeVisible({ timeout: 90_000 });
  await expect(line.getByTestId("handoff-status")).toHaveText("Готово");
  await line.getByRole("link").click();
  await page.waitForURL(/\/tasks\/[0-9a-f-]{36}$/);
  expect(errors).toEqual([]);
});
