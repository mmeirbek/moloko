import { describe, expect, it } from "vitest";

import { shortcutTarget } from "./shortcuts";

const key = (k: string, mods: Partial<{ metaKey: boolean; ctrlKey: boolean; shiftKey: boolean; altKey: boolean }> = {}) => ({
  key: k,
  metaKey: false,
  ctrlKey: false,
  shiftKey: false,
  altKey: false,
  ...mods,
});

describe("shortcutTarget", () => {
  it("⌘K and Ctrl+K open search", () => {
    expect(shortcutTarget(key("k", { metaKey: true }))).toBe("/search");
    expect(shortcutTarget(key("k", { ctrlKey: true }))).toBe("/search");
  });

  it("⌘⇧O opens a new chat (Shift makes the key upper-case)", () => {
    expect(shortcutTarget(key("O", { metaKey: true, shiftKey: true }))).toBe("/chat/new");
  });

  it("plain typing and other combinations do nothing", () => {
    expect(shortcutTarget(key("k"))).toBeNull();
    expect(shortcutTarget(key("o", { ctrlKey: true }))).toBeNull(); // the browser's "open file"
    expect(shortcutTarget(key("k", { ctrlKey: true, altKey: true }))).toBeNull();
    expect(shortcutTarget(key("k", { metaKey: true, shiftKey: true }))).toBeNull();
  });
});
