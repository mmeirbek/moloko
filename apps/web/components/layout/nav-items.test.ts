import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import ru from "@/messages/ru.json";

import { SEARCH, SECTIONS, SIDEBAR_SECTIONS } from "./nav-items";

describe("sidebar places (issue #123)", () => {
  it("lists the sections in the owner's order, search apart from them", () => {
    expect(SECTIONS.map((s) => s.href)).toEqual(["/office/agents", "/schedules", "/artifacts", "/chess", "/videos", "/settings"]);
    expect(SEARCH.href).toBe("/search");
    expect(SIDEBAR_SECTIONS.map((s) => s.href)).not.toContain("/settings"); // the gear is there

  });

  it("the no-model hint names subscriptions, not only API keys", () => {
    expect(ru.chat.noModelsHint).toMatch(/подписк/);
    expect(en.chat.noModelsHint).toMatch(/subscription/);
  });
});
