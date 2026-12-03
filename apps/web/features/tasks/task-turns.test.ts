import { describe, expect, it } from "vitest";

import { turnSeconds } from "./task-turns";

describe("turnSeconds", () => {
  it("is the time between start and finish, to a tenth of a second", () => {
    expect(turnSeconds({ started_at: "2026-12-03T10:00:00Z", finished_at: "2026-12-03T10:00:02.345Z" })).toBe(2.3);
  });
  it("is unknown while the turn runs or when a time is missing", () => {
    expect(turnSeconds({ started_at: "2026-12-03T10:00:00Z", finished_at: null })).toBeNull();
    expect(turnSeconds({ started_at: null, finished_at: "2026-12-03T10:00:00Z" })).toBeNull();
  });
});
