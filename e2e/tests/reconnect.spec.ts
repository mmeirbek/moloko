import { expect, test } from "@playwright/test";

import { api, cliAgent, unique, watchErrors } from "./helpers";

type MessagePage = { items: { role: string; status: string }[] };
type Task = { id: string; status: string };

test("an answer whose stream dropped mid-way arrives in full after the network returns", async ({ page, context, request }) => {
  const errors = watchErrors(page);
  await page.goto("/agents");
  await page.getByTestId("new-chat-sidebar").click();
  await page.waitForURL(/\/chat\/new$/);
  const input = page.getByPlaceholder("Спросить moloko");
  const words = "раз два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать";
  await input.fill(`[[mock:slow]] ${words}`);
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const chatId = page.url().split("/").at(-1)!;
  await expect(page.getByText("Echo: раз")).toBeVisible(); // streaming has begun

  await context.setOffline(true);
  // The server keeps writing the answer without us: wait until it is saved.
  await expect
    .poll(async () => (await api<MessagePage>(request, "GET", `/chats/${chatId}/messages`)).items.find((m) => m.role === "assistant")?.status, {
      timeout: 30_000,
    })
    .toBe("completed");
  await context.setOffline(false);

  await expect(page.getByText(`Echo: ${words}`)).toBeVisible();
  // in the page itself (Next.js keeps a route announcer with role="alert" outside <main>)
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Отправить" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("pending approvals are right after a reconnect", async ({ page, context, request }) => {
  // Needs requests that ask: Claude Code and Codex have full access (only merges and github_api
  // changes ask, and the E2E stack has no GitHub).
  test.fixme(true, "relied on approval cards; Claude Code and Codex run with full access");
  const errors = watchErrors(page);
  const start = async (name: string) => {
    const agent = await cliAgent(request, name.startsWith("Before") ? "claude_code" : "codex");
    const script = '[[mock:tools]][["fs_write",{"path":"r.txt","content":"ok"}]][[/mock:tools]]';
    const started = await api<{ task: Task }>(request, "POST", `/agents/${agent.id}/run`, { title: name, description: script });
    const statusOf = async () => (await api<{ task: Task }>(request, "GET", `/tasks/${started.task.id}`)).task.status;
    await expect.poll(statusOf, { timeout: 60_000 }).toBe("waiting_approval");
    return started.task.id;
  };

  const before = unique("Before");
  const beforeTask = await start(before);
  await page.goto("/approvals");
  const pendingSection = page.locator("section", { has: page.locator("#pending-title") });
  await expect(pendingSection.locator("article[data-approval-id]").filter({ hasText: before })).toBeVisible();

  // While the phone is offline: one request is answered elsewhere, a new one arrives.
  await context.setOffline(true);
  const [approval] = await api<{ id: string }[]>(request, "GET", `/approvals?status=pending&task_id=${beforeTask}`);
  await api(request, "POST", `/approvals/${approval!.id}/approve`);
  const during = unique("During");
  const duringTask = await start(during);
  await context.setOffline(false);

  await expect(pendingSection.locator("article[data-approval-id]").filter({ hasText: during })).toBeVisible();
  await expect(pendingSection.locator("article[data-approval-id]").filter({ hasText: before })).toHaveCount(0);
  expect(errors).toEqual([]);

  // Leave no pending request behind: later tests take the first one they see.
  const [left] = await api<{ id: string }[]>(request, "GET", `/approvals?status=pending&task_id=${duringTask}`);
  await api(request, "POST", `/approvals/${left!.id}/reject`);
});
