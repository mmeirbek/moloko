import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import ru from "@/messages/ru.json";

import { PHONE_TABS, PLACES, SETTINGS } from "./nav-items";

const page = (href: string) => fileURLToPath(new URL(`../../app/(app)${href}/page.tsx`, import.meta.url));

describe("the left bar and the phone's tabs", () => {
  it.each([...PLACES, ...PHONE_TABS, SETTINGS].map((i) => [i.href, i]))("%s has a page, a name and a hint", (_, item) => {
    expect(existsSync(page(item.href)), item.href).toBe(true);
    expect(ru.nav[item.labelKey]).toBeTruthy();
    expect(ru.nav.hints[item.labelKey]).toBeTruthy();
  });

  it("the no-model hint names subscriptions, not only API keys", () => {
    expect(ru.chat.noModelsHint).toMatch(/подписк/);
  });
});
