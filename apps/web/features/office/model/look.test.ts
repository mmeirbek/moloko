import { describe, expect, it } from "vitest";

import { CHARACTER_COUNT, hash, seeded, sheetUrl, variantOf } from "./look";

describe("an agent's look", () => {
  it("is the same for the same id, always one of the baked characters", () => {
    expect(variantOf("agent-1")).toBe(variantOf("agent-1"));
    for (let i = 0; i < 200; i++) {
      const v = variantOf(`id-${i}`);
      expect(v).toBeGreaterThanOrEqual(0);
      expect(v).toBeLessThan(CHARACTER_COUNT);
    }
  });

  it("spreads ids over all characters (a few agents rarely look alike)", () => {
    const ids = Array.from({ length: 600 }, (_, i) => crypto.randomUUID?.() ?? `u-${i}`);
    const counts = new Array<number>(CHARACTER_COUNT).fill(0);
    for (const id of ids) counts[variantOf(id)]!++;
    for (const c of counts) expect(c).toBeGreaterThan(20);
  });

  it("uses FNV-1a and points at the baked sheets", () => {
    expect(hash("")).toBe(2166136261);
    expect(hash("a")).toBe(0xe40c292c);
    expect(sheetUrl(3)).toBe("/office/characters/char_03.png");
  });

  it("seeded randomness repeats", () => {
    const a = seeded(42);
    const b = seeded(42);
    expect([a(), a(), a()]).toEqual([b(), b(), b()]);
  });
});
