import { expect, test } from "@playwright/test";

import { api, cliAgent, unique, watchErrors } from "./helpers";

type Task = { id: string; status: string };

test("agents chip: who works now, what they do, failures until seen", async ({ page, request }) => {
  const errors = watchErrors(page);
  const agent = await cliAgent(request);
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
  // Its agent's row says what it works on (or, if an earlier test keeps it busy, the task waits
  // in the tree under it).
  const work = () => panel.locator('[data-testid="activity-agent"], [data-testid="activity-node"]').filter({ hasText: title });
  await expect(work()).toContainText(agent.name);
  await expect(work()).toContainText(/работает|в очереди/);

  // After a reload the panel shows the same (the store comes back from the snapshot).
  await page.reload();
  await chip.click();
  await expect(work()).toBeVisible();
  await panel.getByRole("link", { name: new RegExp(title) }).first().click();
  await page.waitForURL(new RegExp(`/tasks/${started.task.id}$`));
  await expect(panel).toBeHidden();
  await expect.poll(async () => (await api<{ task: Task }>(request, "GET", `/tasks/${started.task.id}`)).task.status, { timeout: 60_000 }).toBe("completed");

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
