import { expect, test } from "@playwright/test";

import { watchErrors } from "./helpers";

test("chat widgets: callouts, number cards, mermaid diagrams, a broken diagram as code", async ({ page }) => {
  const errors = watchErrors(page); // also any CSP violation by mermaid's SVG
  await page.goto("/chat/new");
  const input = page.getByPlaceholder("Спросить moloko");
  await input.fill("Покажи бюджет [[mock:widgets]]");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);

  const answer = page.locator(".markdown").last();
  await expect(answer.getByTestId("callout")).toHaveCount(4);
  for (const [kind, title] of [
    ["note", "Заметка"],
    ["tip", "Совет"],
    ["warning", "Важно"],
    ["caution", "Осторожно"],
  ]) {
    await expect(answer.locator(`[data-callout=${kind}]`)).toContainText(title);
  }
  await expect(answer.locator("[data-callout=note]")).not.toContainText("[!NOTE]");

  await expect(answer.getByTestId("stat-tile")).toHaveCount(3);
  await expect(answer.getByTestId("stat-tile").first()).toContainText("412 000 ₸");

  const diagrams = answer.getByTestId("mermaid-diagram");
  await expect(diagrams).toHaveCount(3);
  for (const label of ["Зарплата", "Расходы по месяцам", "Жильё"]) {
    await expect(diagrams.locator("svg", { hasText: label })).toHaveCount(1);
  }
  const broken = answer.getByTestId("mermaid-failed");
  await expect(broken).toContainText("Схема не нарисовалась");
  await expect(broken.getByTestId("code-block")).toContainText("((((");

  // The colours come from the theme: drawn again at night, still without a CSP violation.
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(diagrams).toHaveCount(3);
  await page.reload();
  await expect(answer.getByTestId("mermaid-diagram")).toHaveCount(3);
  expect(errors).toEqual([]);
});
