import { expect, test } from "@playwright/test";

import { api, newAgent, unique, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("agents chip: who works now, what they do, the Orchestrator's parts as a tree, failures until seen", async ({ page, request }) => {
  const errors = watchErrors(page);
  const models = await api<{ id: string }[]>(request, "GET", "/models");
  const agent = await newAgent(request, { name: unique("Chip"), model_config_id: models[0]!.id });
  await page.goto("/chat/new");
  const chip = page.getByTestId("agents-chip");
  await expect(chip).toBeVisible();

  // An agent at work: the chip turns green (or amber if an earlier test left an approval) and says so.
  const title = unique("Chip work");
  const started = await api<{ task: Task }>(request, "POST", `/agents/${agent.id}/run`, { title, description: "[[mock:sleep:15]]" });
  await expect(chip).toHaveAttribute("data-tone", /running|waiting/);
  await expect(chip).toHaveAccessibleName(/работает|работают/);
  await chip.click();
  const panel = page.getByTestId("agents-panel");
  const node = panel.getByTestId("activity-node").filter({ hasText: title });
  await expect(node).toContainText(agent.name);
  await expect(node).toHaveAttribute("data-state", /running|queued/);

  // After a reload the panel shows the same (the store comes back from the snapshot).
  await page.reload();
  await chip.click();
  await expect(panel.getByTestId("activity-node").filter({ hasText: title })).toBeVisible();
  await panel.getByTestId("activity-node").filter({ hasText: title }).getByRole("link").first().click();
  await page.waitForURL(new RegExp(`/tasks/${started.task.id}$`));
  await expect(panel).toBeHidden();
  await expect.poll(async () => (await api<{ task: Task }>(request, "GET", `/tasks/${started.task.id}`)).task.status, { timeout: 60_000 }).toBe("completed");

  // The Orchestrator's task with its parts under it.
  const plan = unique("Chip plan");
  await api(request, "POST", "/runs", { title: plan, description: "[[mock:plan:2]] [[mock:slowparts]]" });
  await chip.click();
  const root = panel.getByTestId("activity-node").filter({ hasText: plan }).first();
  await expect(root.getByTestId("activity-node")).toHaveCount(2, { timeout: 30_000 });
  await page.getByTestId("agents-panel-close").click();

  // A failure makes the chip red until the panel is opened once.
  const broken = unique("Chip broken");
  const failed = await api<{ task: Task }>(request, "POST", `/agents/${agent.id}/run`, { title: broken, description: "[[mock:error:auth_failed]]" });
  await expect.poll(async () => (await api<{ task: Task }>(request, "GET", `/tasks/${failed.task.id}`)).task.status, { timeout: 60_000 }).toBe("failed");
  await expect(chip).toHaveAccessibleName(/ошибк/);
  await chip.click();
  await expect(panel.getByTestId("activity-failure").filter({ hasText: broken })).toBeVisible();
  await page.getByTestId("agents-panel-close").click();
  await expect(chip).not.toHaveAccessibleName(/ошибк/);
  expect(errors).toEqual([]);
});
