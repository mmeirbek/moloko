import { expect, test } from "@playwright/test";

import { api, unique, watchErrors } from "./helpers";

test("orchestrator: gives the parts to agents (creating them when none fits), merges, answers simple requests directly, chat hand-off", async ({ page, request }) => {
  const errors = watchErrors(page);
  await page.goto("/agents");
  /** «Новое» → «@Оркестратор …» in the message box → the work runs in that chat; its line
   *  under the message opens the task's own page. */
  const startTask = async (text: string) => {
    const title = `${text} ${unique("run")}`;
    await page.getByTestId("new-chat-sidebar").click();
    await page.waitForURL(/\/chat\/new$/);
    const input = page.getByPlaceholder("Спросить moloko");
    await input.fill(`@Оркестратор ${title}`);
    await expect(page.getByTestId("mention-target")).toContainText("Оркестратор");
    await input.press("Enter");
    await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
    await page.getByTestId("handoff-line").getByRole("link").click();
    await page.waitForURL(/\/tasks\/[0-9a-f-]{36}$/);
    await expect(page.getByTestId("task-request")).toContainText(title);
  };
  await startTask("Compare three laptops [[mock:plan:3]] [[mock:slowparts]]");
  const parts = page.getByTestId("part-agent");
  await expect(parts).toHaveCount(3, { timeout: 30_000 });
  await expect(parts.filter({ hasText: "Researcher" })).toHaveCount(2);
  await expect(parts.filter({ hasText: "Analyst" })).toHaveCount(1);
  await expect(page.getByText(/^Final answer combining/)).toBeVisible({ timeout: 90_000 });
  // Finished work folds into «N шагов»; a tap opens it — the plan is its first step.
  await page.getByTestId("steps-fold").first().click();
  await expect(page.getByTestId("step-plan")).toContainText("3 части");
  // The task as a chat: the request on top, the details in the chat's right panel (open on a computer).
  await expect(page.getByTestId("task-request")).toContainText("Compare three laptops");
  const bar = page.getByTestId("task-sidebar");
  await expect(bar.getByTestId("task-goal")).toContainText("Compare three laptops");
  await expect(bar.getByTestId("plan-part")).toHaveCount(3);
  await expect(bar.getByTestId("task-agents")).toContainText("Orchestrator");
  await expect(bar.getByTestId("task-agents")).toContainText("части: Part 1, Part 3"); // Researcher
  await expect(bar.getByTestId("task-agents")).toContainText("часть: Part 2"); // Analyst
  // The panel folds away and comes back (the steps stay in the conversation).
  await page.getByTestId("chat-panel-toggle").click();
  await expect(bar).toBeHidden();
  await expect(page.getByTestId("step-plan")).toBeVisible();
  await page.getByTestId("chat-panel-toggle").click();
  await expect(bar).toBeVisible();
  // No temporary subagents: the agents it needed are ordinary persistent agents.
  const agents = await api<{ name: string; agent_type: string; archived_at: string | null }[]>(request, "GET", "/agents");
  expect(agents.some((a) => a.agent_type === "subagent")).toBe(false);
  for (const name of ["Researcher", "Analyst"]) {
    expect(agents.some((a) => a.name === name && a.agent_type === "autonomous" && !a.archived_at)).toBe(true);
  }

  await startTask("What time zone is Almaty in?");
  await expect(page.getByText(/^Direct answer:/)).toBeVisible({ timeout: 60_000 });

  // The old office addresses lead to the agents.
  await page.goto("/office/subagents");
  await page.waitForURL(/\/agents$/);
  await page.goto("/office/agents");
  await page.waitForURL(/\/agents$/);

  await page.getByTestId("new-chat-sidebar").click();
  await page.waitForURL(/\/chat\/new$/);
  // The chat hands work to the agents by itself, and says so under the message.
  const input = page.getByPlaceholder("Спросить moloko");
  await input.fill("Plan a trip [[mock:work]] [[mock:plan:2]]");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const line = page.getByTestId("handoff-line");
  await expect(line).toContainText("Передаю агентам: Plan a trip");
  // In the chat (the «готово» notification says it too).
  await expect(page.getByRole("log", { name: "Сообщения" }).getByText(/Final answer combining/)).toBeVisible({ timeout: 90_000 });
  await expect(line.getByTestId("handoff-status")).toHaveText("Готово");
  await line.getByRole("link").click();
  await page.waitForURL(/\/tasks\/[0-9a-f-]{36}$/); // the run's task page
  expect(errors).toEqual([]);
});
