import { expect, test, type Page } from "@playwright/test";

import { watchErrors } from "./helpers";

async function newChat(page: Page) {
  await page.goto("/chat/new");
  return page.getByPlaceholder("Спросить moloko");
}

test("composer: any number of files of any type and size go with one message", async ({ page }) => {
  const errors = watchErrors(page);
  const input = await newChat(page);
  const files = [
    ...Array.from({ length: 6 }, (_, i) => ({ name: `note-${i + 1}.md`, mimeType: "text/markdown", buffer: Buffer.from(`# Note ${i + 1}`) })),
    // a 3 MB binary of an unknown type: stored, shown, and given to the model as a short note
    { name: "archive.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(3 * 1024 * 1024, 7) },
    { name: "data.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") },
  ];
  await page.locator("input[type=file]").setInputFiles(files);
  const chips = page.getByTestId("composer-files").locator("li");
  await expect(chips).toHaveCount(files.length);
  await expect(page.getByTestId("composer-files").locator("li[data-status=done]")).toHaveCount(files.length, { timeout: 30_000 });

  await input.fill("Что в файлах?");
  await input.press("Enter");
  await page.waitForURL(/\/chat\/[0-9a-f-]{36}$/);
  const sent = page.getByRole("list", { name: "Прикреплённые файлы" }).first();
  for (const f of files) await expect(sent.getByText(f.name)).toBeVisible();
  expect(errors).toEqual([]);
});
