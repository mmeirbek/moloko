import { describe, expect, it } from "vitest";

import { claudeCodeView } from "./claude-code-state";

describe("Claude Code card state", () => {
  it("offers to connect only a working sign-in", () => {
    expect(claudeCodeView("signed_in")).toMatchObject({ tone: "ok", canConnect: true, showSteps: false });
    for (const state of ["off", "unreachable", "not_signed_in", "expired", "error"] as const)
      expect(claudeCodeView(state).canConnect).toBe(false);
  });

  it("shows the sign-in steps when there is none or it expired", () => {
    expect(claudeCodeView("not_signed_in").showSteps).toBe(true);
    expect(claudeCodeView("expired")).toMatchObject({ showSteps: true, tone: "bad", canLogout: true });
    expect(claudeCodeView("error")).toMatchObject({ showSteps: false, tone: "bad", canCheck: true });
  });

  it("has no actions when the service is off or does not answer", () => {
    for (const state of ["off", "unreachable"] as const)
      expect(claudeCodeView(state)).toMatchObject({ canCheck: false, canLogout: false, showSteps: false });
    expect(claudeCodeView("not_signed_in")).toMatchObject({ canCheck: false, canLogout: false });
  });
});
