import type { FeedbackResult } from "@moloko/shared-types";
import { describe, expect, it } from "vitest";

import { nextRating, outcome, reasonsFor, toggleReason } from "./feedback";

const base: FeedbackResult = {
  feedback: {
    message_id: "m",
    rating: -1,
    reasons: [],
    note: null,
    scope: "all",
    created_at: "2026-12-03T00:00:00Z",
    updated_at: "2026-12-03T00:00:00Z",
  },
  preference: null,
  rule_rejected: null,
  proposed: [],
};

describe("answer feedback", () => {
  it("offers only the chips that fit the rating", () => {
    expect(reasonsFor(1)).toEqual(["good_format"]);
    expect(reasonsFor(-1)).not.toContain("good_format");
  });

  it("toggles chips and takes a rating back on a second tap", () => {
    expect(toggleReason(["too_long"], "too_long")).toEqual([]);
    expect(toggleReason(["too_long"], "tone")).toEqual(["too_long", "tone"]);
    expect(nextRating(-1, -1)).toBeNull();
    expect(nextRating(1, -1)).toBe(-1);
    expect(nextRating(null, 1)).toBe(1);
  });

  it("says what came of a note", () => {
    expect(outcome(base)).toBe("saved");
    expect(outcome({ ...base, rule_rejected: "truth" })).toBe("rejected");
    const pref = {
      id: "p",
      text: "Короче",
      scope: "all",
      source: "feedback",
      status: "active",
      evidence: 1,
      signal: null,
      source_message_id: "m",
      created_at: "2026-12-03T00:00:00Z",
      updated_at: "2026-12-03T00:00:00Z",
    };
    expect(outcome({ ...base, preference: pref })).toBe("rule");
    expect(outcome({ ...base, proposed: [{ ...pref, status: "proposed" }] })).toBe("proposed");
  });
});
