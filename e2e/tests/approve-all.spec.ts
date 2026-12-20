import { expect, test } from "@playwright/test";

import { api, cliAgent, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("«Одобрить всё»: one click approves every request on the screen and the tasks go on", async ({ page, request }) => {
  // Needs two requests that ask: Claude Code and Codex have full access, so only merges and
  // github_api changes would, and the E2E stack has no GitHub.
  test.fixme(true, "relied on approval cards; Claude Code and Codex run with full access");
  const errors = watchErrors(page);
  const tasks: string[] = [];
  const names: string[] = [];
  for (const n of [1, 2]) {
    const agent = await cliAgent(request, n === 1 ? "claude_code" : "codex");
    names.push(agent.name);
    const script = `[[mock:tools]][["fs_write",{"path":"f${n}.txt","content":"${n}"}]][[/mock:tools]]`;
    const started = await api<{ task: Task }>(request, "POST", `/agents/${agent.id}/run`, { title: `Bulk ${n}`, description: script });
    tasks.push(started.task.id);
  }
  const statusOf = (id: string) => async () => (await api<{ task: Task }>(request, "GET", `/tasks/${id}`)).task.status;
  for (const id of tasks) await expect.poll(statusOf(id), { timeout: 60_000 }).toBe("waiting_approval");

  await page.goto("/approvals");
  const cards = page.locator("article[data-approval-id]");
  for (const name of names) await expect(cards.filter({ hasText: name })).toContainText("Одобрить");
  // Other specs may leave requests pending on a shared stack, so count what the screen shows.
  const pending = await page.locator("article[data-approval-id]").filter({ has: page.getByRole("button", { name: "Одобрить", exact: true }) }).count();
  await page.getByRole("button", { name: `Одобрить всё (${pending})` }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(`Одобрить ${pending} `);
  await dialog.getByRole("button", { name: `Одобрить всё (${pending})` }).click();

  await expect(page.getByRole("status").filter({ hasText: `Одобрено: ${pending}.` })).toBeVisible();
  // Both leave «Ждут решения» and show up under «Недавние решения» as approved.
  await expect(page.getByText("Сейчас ничего не ждёт одобрения.")).toBeVisible();
  for (const name of names) await expect(cards.filter({ hasText: name })).toContainText("одобрено");
  for (const id of tasks) await expect.poll(statusOf(id), { timeout: 60_000 }).toBe("completed");
  expect(errors).toEqual([]);
});
