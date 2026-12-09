import { expect, test } from "@playwright/test";

import { api, newAgent, unique, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("«Одобрить всё»: one click approves every request on the screen and the tasks go on", async ({ page, request }) => {
  const errors = watchErrors(page);
  const models = await api<{ id: string }[]>(request, "GET", "/models");
  const tasks: string[] = [];
  const names: string[] = [];
  for (const n of [1, 2]) {
    names.push(unique(`Bulk${n}`));
    const agent = await newAgent(request, {
      name: names[n - 1]!,
      model_config_id: models[0]!.id,
      autonomy_level: "supervised", // every write asks
      allowed_tools: ["fs_write"],
    });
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
