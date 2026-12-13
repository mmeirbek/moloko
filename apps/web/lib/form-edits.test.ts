import { describe, expect, it } from "vitest";

import { withEdits } from "./form-edits";

describe("withEdits", () => {
  it("shows and saves the server's latest value for a field the owner did not touch", () => {
    const latest = { limit: "50", hardStop: true }; // hard stop switched on from the phone meanwhile
    expect(withEdits(latest, { limit: "20" })).toEqual({ limit: "20", hardStop: true });
  });

  it("keeps the owner's own change even when it matches an older server value", () => {
    expect(withEdits({ semantic: true }, { semantic: false })).toEqual({ semantic: false });
  });
});
