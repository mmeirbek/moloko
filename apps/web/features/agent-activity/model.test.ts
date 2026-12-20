import { describe, expect, it } from "vitest";

import {
  agentNow,
  FAILED_FOR_MS,
  summarize,
  unseenFailures,
  workTree,
  type ActivityAgent,
  type ActivitySource,
  type ActivityTask,
} from "./model";

const now = Date.parse("2026-12-19T03:00:00Z");
const ago = (ms: number) => new Date(now - ms).toISOString();

const agent = (id: string, status = "idle", agent_type = "autonomous"): ActivityAgent => ({ id, name: id, status, agent_type, current_task_id: null });
const task = (id: string, extra: Partial<ActivityTask> = {}): ActivityTask => ({
  id,
  title: `Задача ${id}`,
  status: "running",
  agent_id: null,
  parent_task_id: null,
  depends_on: [],
  run_id: null,
  progress: 0,
  created_at: ago(60_000),
  ...extra,
});
const source = (over: Partial<ActivitySource> = {}): ActivitySource => ({
  agents: {},
  tasks: {},
  approvals: {},
  runs: {},
  lastMessage: {},
  ...over,
});
const byId = <T extends { id: string }>(...rows: T[]) => Object.fromEntries(rows.map((r) => [r.id, r]));

describe("the chip's dot", () => {
  it("is grey when nobody works, green when agents work", () => {
    expect(summarize(source({ agents: byId(agent("a")) }), 0, now).tone).toBe("idle");
    const busy = source({ agents: byId(agent("a", "working"), agent("b", "waiting"), agent("c")) });
    expect(summarize(busy, 0, now)).toEqual({ tone: "running", running: 2, waiting: 0, failed: 0 });
  });

  it("ignores old subagents and removed agents", () => {
    const old = source({ agents: byId(agent("s", "working", "subagent"), { ...agent("gone", "working"), archived_at: ago(1) }) });
    expect(summarize(old, 0, now).tone).toBe("idle");
  });

  it("is amber while something waits for the owner — a pending approval, or a task stopped for one", () => {
    const pending = source({
      agents: byId(agent("a", "working")),
      tasks: byId(task("t", { status: "waiting_approval" }), task("u", { status: "waiting_approval" })),
      approvals: { p: { agent_id: "a", task_id: "t", status: "pending" }, q: { agent_id: "a", task_id: "x", status: "approved" } },
    });
    // t is counted once (its approval), u without an approval in the store counts too
    expect(summarize(pending, 0, now)).toMatchObject({ tone: "waiting", waiting: 2, running: 1 });
  });

  it("is red for a failure the owner has not seen, and only for a day", () => {
    const failed = source({ tasks: byId(task("f", { status: "failed", completed_at: ago(5 * 60_000) })) });
    expect(summarize(failed, 0, now)).toMatchObject({ tone: "failed", failed: 1 });
    expect(summarize(failed, now - 60_000, now).tone).toBe("idle"); // looked after it failed
    const old = source({ tasks: byId(task("f", { status: "failed", completed_at: ago(FAILED_FOR_MS + 1) })) });
    expect(summarize(old, 0, now).tone).toBe("idle");
    expect(unseenFailures(byId(task("c", { status: "cancelled", completed_at: ago(1) })), 0, now)).toEqual([]);
    const retried = byId(task("f", { status: "failed", completed_at: ago(1000) }), task("g", { retry_of_id: "f" }));
    expect(unseenFailures(retried, 0, now)).toEqual([]);
  });

  it("waiting beats a failure, a failure beats work", () => {
    const tasks = byId(task("f", { status: "failed", completed_at: ago(1000) }), task("w", { status: "waiting_approval" }));
    expect(summarize(source({ agents: byId(agent("a", "working")), tasks }), 0, now).tone).toBe("waiting");
    const failedOnly = byId(task("f", { status: "failed", completed_at: ago(1000) }));
    expect(summarize(source({ agents: byId(agent("a", "working")), tasks: failedOnly }), 0, now).tone).toBe("failed");
  });
});

describe("the work tree", () => {
  it("puts the Orchestrator's parts under its task, finished ones too, and says who waits for whom", () => {
    const src = source({
      agents: byId(agent("boss", "waiting", "orchestrator"), agent("r", "working"), agent("w")),
      tasks: byId(
        task("root", { agent_id: "boss", status: "waiting", created_at: ago(600_000) }),
        task("p1", { agent_id: "r", parent_task_id: "root", run_id: "run1", created_at: ago(500_000) }),
        task("p2", { agent_id: "w", parent_task_id: "root", status: "queued", depends_on: ["p1"], created_at: ago(400_000) }),
        task("p0", { agent_id: "w", parent_task_id: "root", status: "completed", created_at: ago(550_000), completed_at: ago(450_000) }),
        task("old", { status: "completed", completed_at: ago(1000) }),
      ),
      lastMessage: { run1: { step: 3, text: "Читаю **документацию** по API, потом сравню." } },
    });
    const tree = workTree(src);
    expect(tree.map((n) => n.task.id)).toEqual(["root"]);
    const [root] = tree;
    expect(root!.state).toBe("running");
    expect(root!.children.map((c) => [c.task.id, c.state])).toEqual([
      ["p0", "done"],
      ["p1", "running"],
      ["p2", "blocked"],
    ]);
    expect(root!.children[1]!.activity).toBe("Читаю документацию по API, потом сравню");
    expect(root!.children[1]!.step).toBe(3);
    expect(root!.children[2]!.waitsFor).toEqual(["Задача p1"]);
    expect(root!.percent).toBe(33);
  });

  it("marks a task the owner must answer, and a paused agent's task", () => {
    const src = source({
      agents: byId(agent("a", "paused"), agent("b", "working")),
      tasks: byId(task("t1", { agent_id: "a" }), task("t2", { agent_id: "b" })),
      approvals: { p: { agent_id: "b", task_id: "t2", status: "pending" } },
    });
    const states = Object.fromEntries(workTree(src).map((n) => [n.task.id, n.state]));
    expect(states).toEqual({ t1: "paused", t2: "needsOwner" });
  });

  it("leaves out an attempt replaced by a retry and survives a parent loop", () => {
    const src = source({
      tasks: byId(
        task("a", { status: "failed", completed_at: ago(1) }),
        task("b", { retry_of_id: "a" }),
        task("x", { parent_task_id: "y" }),
        task("y", { parent_task_id: "x" }),
      ),
    });
    // x and y are each other's parent and both live: neither is a root, nothing loops
    expect(workTree(src).map((n) => n.task.id)).toEqual(["b"]);
  });
});

describe("one agent now", () => {
  it("is free with nothing in hand", () => {
    const cc = agent("cc");
    expect(agentNow(source({ agents: byId(cc) }), cc)).toMatchObject({ state: "free", task: undefined, lastStep: null });
  });

  it("works on the task it holds and says its latest step", () => {
    const cc = { ...agent("cc", "working"), current_task_id: "t1" };
    const t1 = task("t1", { agent_id: "cc", run_id: "r1" });
    const src = source({ agents: byId(cc), tasks: byId(t1), lastMessage: { r1: { step: 3, text: "Читаю **файлы** проекта" } }, runs: { r1: { steps: 2 } } });
    expect(agentNow(src, cc)).toMatchObject({ state: "working", task: t1, lastStep: "Читаю файлы проекта", step: 3 });
  });

  it("waits for the owner on a pending approval or when paused", () => {
    const cc = { ...agent("cc", "working"), current_task_id: "t1" };
    const t1 = task("t1", { agent_id: "cc" });
    const asking = source({ agents: byId(cc), tasks: byId(t1), approvals: { a1: { agent_id: "cc", task_id: "t1", status: "pending" } } });
    expect(agentNow(asking, cc).state).toBe("needsYou");
    const paused = { ...cc, status: "paused" };
    expect(agentNow(source({ agents: byId(paused), tasks: byId(t1) }), paused)).toMatchObject({ state: "needsYou", paused: true });
  });

  it("names the failed task when the agent stopped on an error", () => {
    const cx = agent("cx", "failed");
    const old = task("old", { agent_id: "cx", status: "failed", completed_at: ago(3_600_000) });
    const last = task("last", { agent_id: "cx", status: "failed", completed_at: ago(60_000) });
    const src = source({ agents: byId(cx), tasks: byId(old, last) });
    expect(agentNow(src, cx)).toMatchObject({ state: "failed", task: last, lastStep: null });
  });
});
