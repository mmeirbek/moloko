import { expect, test } from "@playwright/test";

import { api, cliAgent, unique, watchErrors } from "./helpers";

test("work list: «@agent» makes a task, work from the chat goes to the agents, a question waits for the owner", async ({ page, request }) => {
  const errors = watchErrors(page);
  const writer = await cliAgent(request);

  const question = `${unique("Какой сайт нужен")}?`;
  // «@Wri…» suggests the agent; the message becomes its task, worked on and answered in the chat.
  await page.goto("/chat/new");
  const input = page.getByPlaceholder("Спросить moloko");
  await input.fill("@Cla");
  await page.getByRole("list", { name: "Кому поручить" }).getByRole("button", { name: writer.name }).click();
  await expect(input).toHaveValue(`@${writer.name} `);
  await input.pressSequentially(question);
  await expect(page.getByTestId("mention-target")).toContainText(writer.name);
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("handoff-line")).toContainText(`Передаю ${writer.name}: ${question}`);
  // The mock echoes the agent's first message: its recent work, then the task (own paragraph).
  await expect(page.getByRole("heading", { name: `Task: ${question}` }).first()).toBeVisible({ timeout: 60_000 });
  // Its answer ends with a question: the task waits for the owner, at the top of the list.
  const waiting = page.getByTestId("work-waiting");
  await expect(waiting.getByTestId("work-task").filter({ hasText: question })).toBeVisible();
  await expect(waiting).toContainText("ждёт вашего ответа");

  // A plain request for work goes to the agents by itself; their answer comes into the chat.
  await page.getByTestId("new-chat-sidebar").click();
  await page.waitForURL(/\/chat\/new$/);
  await input.fill("Почини форму входа [[mock:work]]");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("handoff-line")).toContainText("Передаю Claude Code: Почини форму входа", { timeout: 30_000 });
  await expect(page.getByText("[[agents]]")).toHaveCount(0); // the chat's marker answer is never shown
  await expect(page.getByRole("heading", { name: /^Task: Почини форму входа/ }).first()).toBeVisible({ timeout: 90_000 });
  // The chat stands for that work under «Сегодня» (no second entry for its task).
  await expect(page.getByTestId("work-today").getByTestId("work-chat").filter({ hasText: "Почини форму входа" })).toBeVisible();
  await expect(page.getByTestId("work-list").getByTestId("work-task").filter({ hasText: "Почини форму входа" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("work the chat handed to an agent can be cancelled right under the message", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/chat/new");
  const input = page.getByPlaceholder("Спросить moloko");
  // «@Claude Code …» hands it over without the chat's model, so only the agent sleeps.
  await input.fill("@Claude Code Собери отчёт [[mock:sleep:30]]");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const line = page.getByTestId("handoff-line");
  await expect(line).toContainText("Передаю Claude Code: Собери отчёт", { timeout: 30_000 });
  await line.getByTestId("handoff-cancel").click();
  await page.getByTestId("confirm-dialog").getByRole("button", { name: "Отменить" }).click();
  await expect(line.getByTestId("handoff-status")).toHaveText("Отменена", { timeout: 30_000 });
  await expect(line.getByTestId("handoff-cancel")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a task for a busy agent waits in line and starts by itself", async ({ page, request }) => {
  const errors = watchErrors(page);
  const agent = await cliAgent(request);
  type Started = { task: { id: string }; run: { id: string } | null };
  await api<Started>(request, "POST", `/agents/${agent.id}/run`, { title: "First", description: "[[mock:sleep:4]]" });
  const second = await api<Started>(request, "POST", `/agents/${agent.id}/run`, { title: "Second", description: "Echo me" });
  expect(second.run).toBeNull(); // not refused: in line
  await page.goto(`/tasks/${second.task.id}`);
  await expect(page.getByText("В очереди").first()).toBeVisible();
  const box = page.getByTestId("composer-inLine");
  await expect(box).toContainText("начнётся сама");
  // Notes and files wait for it: the agent reads them first thing when it starts.
  await box.locator("input[type=file]").setInputFiles({ name: "brief.txt", mimeType: "text/plain", buffer: Buffer.from("Short.") });
  await expect(box.locator("[data-attachment='brief.txt']")).toBeVisible();
  await box.getByRole("textbox").fill("Отвечай коротко");
  await box.getByRole("textbox").press("Enter");
  await expect(box.getByRole("status")).toContainText("прочитает, как только возьмёт задачу", { timeout: 15_000 });
  await expect(page.getByTestId("owner-note").filter({ hasText: "Файлы в рабочей папке задачи: inbox/brief.txt" })).toBeVisible();
  await expect(page.getByTestId("task-result")).toContainText("Echo:", { timeout: 60_000 });
  expect(errors).toEqual([]);
});

test("favourites and projects: star a chat from its menu, move it to a project, find it there", async ({ page, request }) => {
  const errors = watchErrors(page);
  const title = unique("Звёздный чат");
  const chat = await api<{ id: string }>(request, "POST", "/chats", { title });
  const project = unique("Проект");
  await page.goto(`/chat/${chat.id}`);
  const row = page.getByTestId("work-list").getByTestId("work-chat").filter({ hasText: title });
  await row.hover();
  await page.getByRole("button", { name: `Действия: ${title}` }).click();
  await page.getByTestId("row-menu-star").click();
  await expect(page.getByTestId("work-starred").getByText(title)).toBeVisible();
  // The chat's own header: its project.
  await page.getByTestId("chat-project").click();
  const move = page.getByTestId("move-dialog");
  await move.getByPlaceholder("Название проекта").fill(project);
  await move.getByRole("button", { name: "Создать" }).click();
  await expect(page.getByTestId("chat-project")).toContainText(project);
  await page.getByTestId("sidebar-sections").getByRole("link", { name: "Проекты" }).click();
  await page.getByTestId("projects-list").getByTestId("project-row").filter({ hasText: project }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("project-chats").getByText(title)).toBeVisible();
  await page.reload(); // the page stands on its own address
  await expect(page.getByTestId("project-chats").getByText(title)).toBeVisible();
  expect(errors).toEqual([]);
});
