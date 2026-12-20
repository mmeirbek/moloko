import { expect, test } from "@playwright/test";

import { api, cliAgent, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("approve and don't ask again: the agent goes on without asking, until the owner takes it back", async ({ page, request }) => {
  // Needs a request that asks: Claude Code has full access, so only a merge or a github_api
  // change would, and the E2E stack has no GitHub. The list and «Убрать» are on /agents.
  test.fixme(true, "relied on an approval card; Claude Code and Codex run with full access");
  const errors = watchErrors(page);
  const agent = await cliAgent(request);
  const script = `[[mock:tools]][["fs_write",{"path":"a.txt","content":"A"}],["fs_write",{"path":"b.txt","content":"B"}]][[/mock:tools]]`;
  const started = await api<{ task: Task }>(request, "POST", `/agents/${agent.id}/run`, { title: "Two files", description: script });
  const statusOf = async () => (await api<{ task: Task }>(request, "GET", `/tasks/${started.task.id}`)).task.status;
  await expect.poll(statusOf, { timeout: 60_000 }).toBe("waiting_approval");

  await page.goto("/approvals");
  const card = page.locator("article[data-approval-id]").first();
  await expect(card).toContainText("агент сможет записывать файлы в своей папке без вопросов");
  await card.getByRole("button", { name: "Одобрить и больше не спрашивать" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(`${agent.name} сможет записывать файлы в своей папке без вашего одобрения`);
  await dialog.getByRole("button", { name: "Одобрить и больше не спрашивать" }).click();

  // The second write did not ask.
  await expect.poll(statusOf, { timeout: 60_000 }).toBe("completed");

  // The agent page lists it; «Убрать» makes it ask again.
  await page.goto("/agents");
  const box = page.locator(`[data-agent-id="${agent.id}"]`).getByTestId("standing-approvals");
  await expect(box).toContainText("Разрешено без вопросов");
  await expect(box).toContainText("записывать файлы в своей папке");
  await box.getByRole("button", { name: "Убрать" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Убрать" }).click();
  await expect(box).toBeHidden();
  expect(errors).toEqual([]);
});
