import { describe, expect, it } from "vitest";

import { CLOSE_DISTANCE, dragOffset, isPhone, shouldClose } from "./sheet";

describe("the agent sheet", () => {
  it("is a bottom sheet on phones only", () => {
    expect(isPhone(390)).toBe(true);
    expect(isPhone(767)).toBe(true);
    expect(isPhone(768)).toBe(false);
  });
  it("follows the finger down, barely up", () => {
    expect(dragOffset(50)).toBe(50);
    expect(dragOffset(-40)).toBe(-10);
    expect(dragOffset(-400)).toBe(-24);
  });
  it("closes when dragged far enough or flicked down, otherwise snaps back", () => {
    expect(shouldClose(CLOSE_DISTANCE + 1, 0, 600)).toBe(true);
    expect(shouldClose(60, 0.1, 600)).toBe(false);
    expect(shouldClose(30, 1.2, 600)).toBe(true);
    expect(shouldClose(8, 2, 600)).toBe(false);
    expect(shouldClose(-50, 3, 600)).toBe(false);
    // a short sheet closes after a third of its height
    expect(shouldClose(80, 0, 200)).toBe(true);
  });
});
