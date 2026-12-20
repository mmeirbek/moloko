import { expect, test } from "@playwright/test";

import { api, cliAgent, unique } from "./helpers";

/** Spec 25.3 targets on a normal home network: main page ≤ 3 s, saved chat ≤ 2 s,
 *  realtime event shown ≤ 1 s. Measured here on the server's own network (a lower bound);
 *  the numbers are printed for docs/performance.md. */
test("performance targets", async ({ page, request }) => {
  const results: Record<string, number> = {};

  let started = Date.now();
  await page.goto("/chat");
  await expect(page.getByPlaceholder("Спросить moloko")).toBeVisible();
  results.mainPageMs = Date.now() - started;

  const chat = await api<{ id: string }>(request, "POST", "/chats", {});
  started = Date.now();
  await page.goto(`/chat/${chat.id}`);
  await expect(page.getByPlaceholder("Спросить moloko")).toBeVisible();
  results.savedChatMs = Date.now() - started;

  const agent = await cliAgent(request);
  await page.goto("/agents");
  await expect(page.locator("[data-agent-id]")).toHaveCount(2);
  await page.waitForTimeout(1000); // the realtime socket is connected
  const name = unique("Realtime");
  started = Date.now();
  const run = await api<{ task: { id: string } }>(request, "POST", `/agents/${agent.id}/run`, { title: name, description: "" });
  await expect(page.getByRole("link", { name: new RegExp(name) }).first()).toBeVisible({ timeout: 5000 });
  results.realtimeEventMs = Date.now() - started;
  // Leave the agent free for the next tests.
  await expect
    .poll(async () => (await api<{ task: { status: string } }>(request, "GET", `/tasks/${run.task.id}`)).task.status, { timeout: 60_000 })
    .toBe("completed");

  started = Date.now();
  await page.getByRole("link", { name: "Расписание" }).first().click();
  await expect(page).toHaveURL(/\/schedules/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  results.sectionSwitchMs = Date.now() - started;

  console.log("PERF", JSON.stringify(results));
  expect(results.mainPageMs).toBeLessThanOrEqual(3000);
  expect(results.savedChatMs).toBeLessThanOrEqual(2000);
  expect(results.realtimeEventMs).toBeLessThanOrEqual(1000);
});
