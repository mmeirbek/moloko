import { expect, test } from "@playwright/test";

import { api, cliAgent, watchErrors } from "./helpers";

test("tools: Claude Code (full access) runs them in the sandbox without asking; visible and audited", async ({ page, request }) => {
  const errors = watchErrors(page);
  await page.goto("/settings/integrations");
  await page.locator("summary", { hasText: "Песочница и веб" }).click();
  await page.locator("summary", { hasText: "Инструменты агентов" }).click();
  await expect(page.getByText("Песочница работает.")).toBeVisible();
  await expect(page.locator("[data-tool=fs_write]").getByText("Записать файл")).toBeVisible();

  const agent = await cliAgent(request);
  const script =
    `Sandbox test [[mock:tools]][["fs_write",{"path":"hello.py","content":"print('hi from sandbox')"}],` +
    `["terminal_run",{"command":"python hello.py"}]][[/mock:tools]]`;
  const started = await api<{ task: { id: string } }>(request, "POST", `/agents/${agent.id}/run`, { title: "Sandbox test", description: script });
  await page.goto(`/tasks/${started.task.id}`);
  await expect(page.getByText("Готово").first()).toBeVisible({ timeout: 60_000 });
  // Nothing asked the owner on the way.
  expect(await api<unknown[]>(request, "GET", `/approvals?task_id=${started.task.id}`)).toEqual([]);
  // The agent's steps, folded once done («2 шага»): a tap opens them; a command is a small
  // terminal — `$ command`, then what it printed.
  await page.getByTestId("steps-fold").first().click();
  const call = page.getByTestId("step-tool").filter({ hasText: "Скрипт python" }); // what it is for, not the command
  const box = call.getByTestId("terminal-box");
  await expect(box).toContainText("python hello.py"); // the command itself
  await expect(box).toContainText("hi from sandbox");
  await expect(page.getByTestId("file-browser").getByText("hello.py")).toBeVisible();
  // «Что получилось» under the answer: the file it wrote, one tap away.
  await page.getByTestId("task-outcome").getByRole("button", { name: "hello.py" }).click();
  await expect(page.getByTestId("outcome-file").getByText("print('hi from sandbox')")).toBeVisible();
  await page.keyboard.press("Escape");

  await page.goto("/settings/audit");
  await page.getByLabel("Раздел").selectOption("tool.");
  await expect(page.locator("[data-audit-action='tool.executed']").first()).toBeVisible();
  expect(errors).toEqual([]);
});
