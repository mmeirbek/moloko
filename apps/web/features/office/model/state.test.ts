import { describe, expect, it } from "vitest";

import { behaviourFor, DONE_FOR_MS, factsOf, failedLately, officeStateOf, type Facts } from "./state";

const none: Facts = { approvals: 0, taskWaitsForOwner: false, recent: null };
const now = Date.parse("2026-12-03T12:00:00Z");
const ago = (ms: number) => new Date(now - ms).toISOString();

describe("server status → office state", () => {
  it("busy statuses work at the desk, the rest rest or wander", () => {
    for (const s of ["planning", "working", "waiting", "reviewing"]) expect(officeStateOf(s, none)).toBe("working");
    expect(officeStateOf("paused", none)).toBe("paused");
    expect(officeStateOf("completed", none)).toBe("done");
    expect(officeStateOf("failed", none)).toBe("done");
    expect(officeStateOf("idle", none)).toBe("idle");
    expect(officeStateOf("something-new", none)).toBe("idle");
  });

  it("waiting for the owner beats everything: a pending approval or a task waiting for approval", () => {
    expect(officeStateOf("working", { ...none, approvals: 1 })).toBe("needsOwner");
    expect(officeStateOf("paused", { ...none, approvals: 2 })).toBe("needsOwner");
    expect(officeStateOf("waiting", { ...none, taskWaitsForOwner: true })).toBe("needsOwner");
  });

  it("an idle agent whose task ended a moment ago is done (persistent agents go completed → idle at once)", () => {
    expect(officeStateOf("idle", { ...none, recent: "completed" })).toBe("done");
    expect(officeStateOf("idle", { ...none, recent: "failed" })).toBe("done");
    expect(failedLately("idle", { ...none, recent: "failed" })).toBe(true);
    expect(failedLately("failed", none)).toBe(true);
    expect(failedLately("completed", { ...none, recent: "failed" })).toBe(false);
  });
});

describe("facts from the store", () => {
  const agent = { id: "a", status: "idle", current_task_id: "t2" };
  it("counts only this agent's pending approvals and sees a task waiting for approval", () => {
    const f = factsOf(
      agent,
      { t2: { id: "t2", agent_id: "a", status: "waiting_approval" } },
      { x: { agent_id: "a", status: "pending" }, y: { agent_id: "a", status: "approved" }, z: { agent_id: "b", status: "pending" } },
      now,
    );
    expect(f).toEqual({ approvals: 1, taskWaitsForOwner: true, recent: null });
  });

  it("reads the latest finished task, and forgets it after a while", () => {
    const tasks = {
      old: { id: "old", agent_id: "a", status: "failed", completed_at: ago(DONE_FOR_MS / 2) },
      new: { id: "new", agent_id: "a", status: "completed", completed_at: ago(60_000) },
      other: { id: "other", agent_id: "b", status: "failed", completed_at: ago(1000) },
    };
    expect(factsOf({ id: "a", status: "idle" }, tasks, {}, now).recent).toBe("completed");
    expect(factsOf({ id: "a", status: "idle" }, tasks, {}, now + DONE_FOR_MS).recent).toBeNull();
  });
});

describe("office state → behaviour", () => {
  it("working types at the desk with the screen on; reviewing reads", () => {
    expect(behaviourFor("working")).toMatchObject({ place: "desk", pose: "type", screen: true, bubble: null });
    expect(behaviourFor("working", { reviewing: true }).pose).toBe("read");
  });
  it("needs the owner: goes to the owner's desk, raises a hand, shows «!»", () => {
    expect(behaviourFor("needsOwner")).toMatchObject({ place: "owner", pose: "raise", bubble: "needs" });
  });
  it("done rests on a lounge sofa (a red mark when it failed); idle wanders; paused holds still", () => {
    expect(behaviourFor("done")).toMatchObject({ place: "lounge", pose: "sit", bubble: "done", screen: false });
    expect(behaviourFor("done", { failed: true }).bubble).toBe("failed");
    expect(behaviourFor("idle")).toMatchObject({ place: "wander", bubble: null });
    expect(behaviourFor("paused")).toMatchObject({ place: "desk", animated: false, screen: false, bubble: "pause" });
  });
});
