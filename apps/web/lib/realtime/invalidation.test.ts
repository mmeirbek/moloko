import type { EventEnvelope } from "@moloko/shared-types";
import type { QueryKey } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { agentKeys, systemStateKey, taskKeys } from "@/lib/api/agents";
import { artifactKeys } from "@/lib/api/artifacts";
import { feedKeys } from "@/lib/api/projects";
import { runKeys } from "@/lib/api/runs";
import { toolingKeys } from "@/lib/api/tooling";

import { staleFilter } from "./invalidation";

function event(type: string, payload: Record<string, unknown> = {}, ids: Partial<EventEnvelope> = {}): EventEnvelope {
  return {
    id: "e1",
    seq: 1,
    type: type as EventEnvelope["type"],
    version: 1,
    timestamp: "",
    agent_id: "a1",
    task_id: "t1",
    run_id: "r1",
    payload,
    ...ids,
  };
}

/** What a phone may have cached while agents work: their task, another task, the lists. */
const cached: Record<string, QueryKey> = {
  detail: taskKeys.detail("t1"),
  events: taskKeys.events("t1"),
  turns: [...taskKeys.turns("t1"), "running"],
  toolCalls: [...toolingKeys.taskCalls("t1"), "running"],
  runTree: runKeys.tree("r1"),
  agentMessages: agentKeys.messages("a1", "all"),
  otherDetail: taskKeys.detail("t2"),
  otherEvents: taskKeys.events("t2"),
  list: taskKeys.list("all", ""),
  feed: feedKeys.tasks,
  agentTasks: agentKeys.tasks("a1"),
  agents: agentKeys.all,
  system: systemStateKey,
};

function refreshed(e: EventEnvelope): string[] {
  const stale = staleFilter(e);
  return Object.entries(cached)
    .filter(([, key]) => stale?.(key))
    .map(([name]) => name)
    .sort();
}

const OWN = ["detail", "events", "runTree", "toolCalls", "turns"];
const EVERY_TASK_QUERY = Object.keys(cached).filter((name) => name !== "agents").sort();

describe("staleFilter", () => {
  it.each([
    ["turn.updated", {}],
    ["agent.codex_step", { text: "ls" }],
    ["workspace.files_changed", {}],
    ["task.updated", { progress: 40, task: { id: "t1", progress: 40 } }],
    ["task.updated", { checklist: [{ text: "Fix", status: "in_progress" }], task: { id: "t1" } }],
  ])("a step of a busy run (%s) refreshes only its own task and run", (type, payload) => {
    expect(refreshed(event(type, payload))).toEqual(OWN);
  });

  it("an agent's step message also refreshes its correspondence", () => {
    expect(refreshed(event("agent.message", { text: "hi" }))).toEqual([...OWN, "agentMessages"].sort());
  });

  it.each([
    ["task.created", { task: {} }],
    ["task.completed", { old_status: "running", new_status: "completed" }],
    ["task.updated", { old_status: "queued", new_status: "running" }],
    ["task.updated", { reason: "waiting_for_agent" }],
    ["plan.decided", {}],
  ])("%s may change a status or a list: every task query", (type, payload) => {
    expect(refreshed(event(type, payload))).toEqual(EVERY_TASK_QUERY);
  });

  it("a step without a task falls back to every task query", () => {
    expect(refreshed(event("agent.message", {}, { task_id: null }))).toEqual(EVERY_TASK_QUERY);
  });

  it("agent changes refresh the agents, steps do not", () => {
    expect(refreshed(event("agent.status_changed", {}))).toEqual(["agents"]);
    expect(refreshed(event("agent.codex_step", {}))).not.toContain("agents");
  });

  it("unrelated events refresh nothing", () => {
    expect(staleFilter(event("moloko.reached_out", {}))).toBeNull();
  });
});

describe("artifact events", () => {
  it("refresh the artifact lists, cards and viewer, not the task lists", () => {
    const stale = staleFilter(event("artifact.updated", { artifact_id: "x1", version: 2 }));
    expect(stale?.(artifactKeys.list({ taskId: "t1" }))).toBe(true);
    expect(stale?.(artifactKeys.detail("x1"))).toBe(true);
    expect(stale?.(taskKeys.list("all", ""))).toBe(false);
  });
});
