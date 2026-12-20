/**
 * The agents chip and its panel: what the agents are doing, read from the realtime store
 * (snapshot + events from the server). Pure: tested. Nothing here decides or changes state;
 * the only thing of the browser's own is when the owner last looked at the failures.
 */
import { cleanActivity, taskPercent } from "./text";

/** The chip's dot: someone waits for the owner, something failed and was not seen, work goes on, all quiet. */
export type Tone = "waiting" | "failed" | "running" | "idle";

/** One task's state in the panel. */
export type NodeState = "needsOwner" | "running" | "blocked" | "paused" | "queued" | "done" | "failed" | "cancelled";

/** A failure stops being "recent" after this long, seen or not. */
export const FAILED_FOR_MS = 24 * 3600_000;
/** Deeper sub-tasks are not drawn (the task page shows them all). */
export const MAX_DEPTH = 4;

const BUSY_AGENT = new Set(["planning", "working", "waiting", "reviewing"]);
const TERMINAL = new Set(["completed", "failed", "cancelled"]);

/** The parts of the store this needs (structural, so the generated API types fit). */
export interface ActivityAgent {
  id: string;
  name: string;
  status: string;
  agent_type: string;
  archived_at?: string | null;
  current_task_id?: string | null;
}
export interface ActivityTask {
  id: string;
  title: string;
  status: string;
  status_reason?: string | null;
  agent_id: string | null;
  parent_task_id: string | null;
  retry_of_id?: string | null;
  depends_on: string[];
  run_id: string | null;
  progress: number;
  created_at: string;
  updated_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}
export interface ActivityApproval {
  agent_id: string;
  task_id: string;
  status: string;
}
export interface ActivitySource {
  agents: Record<string, ActivityAgent>;
  tasks: Record<string, ActivityTask>;
  approvals: Record<string, ActivityApproval>;
  runs: Record<string, { steps: number }>;
  lastMessage: Record<string, { step: number; text: string }>;
}

export interface Summary {
  tone: Tone;
  /** agents busy with a task */
  running: number;
  /** things waiting for the owner: pending approvals, and tasks stopped for one */
  waiting: number;
  /** failed tasks the owner has not seen in the panel yet */
  failed: number;
}

export interface WorkNode {
  task: ActivityTask;
  agent: ActivityAgent | undefined;
  state: NodeState;
  /** what it is doing right now, a few words of the latest message */
  activity: string | null;
  /** 0–100 when known */
  percent: number | null;
  /** the run's step, 0 = unknown */
  step: number;
  /** the titles of the unfinished tasks it waits for */
  waitsFor: string[];
  /** when it started (or was created) and, when finished, ended — ms */
  since: number;
  until: number | null;
  children: WorkNode[];
}

const at = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);
const endedAt = (t: ActivityTask) => at(t.completed_at ?? t.updated_at ?? t.created_at);

/** Agents that are shown at all: the owner's and the Orchestrator (old subagents never come back). */
export function shownAgents(agents: Record<string, ActivityAgent>): ActivityAgent[] {
  return Object.values(agents).filter((a) => !a.archived_at && a.agent_type !== "subagent");
}

/** Failed tasks newer than both the owner's last look and FAILED_FOR_MS, newest first (a
 *  failure already started over is not news). */
export function unseenFailures(tasks: Record<string, ActivityTask>, seenAt: number, now: number): ActivityTask[] {
  const after = Math.max(seenAt, now - FAILED_FOR_MS);
  const all = Object.values(tasks);
  const retried = new Set(all.map((t) => t.retry_of_id).filter(Boolean));
  return all
    .filter((t) => t.status === "failed" && !retried.has(t.id) && endedAt(t) > after)
    .sort((a, b) => endedAt(b) - endedAt(a));
}

function pendingTaskIds(approvals: Record<string, ActivityApproval>): Set<string> {
  const ids = new Set<string>();
  for (const a of Object.values(approvals)) if (a.status === "pending" && a.task_id) ids.add(a.task_id);
  return ids;
}

/** What the chip says. Waiting for the owner comes first: it blocks the work. */
export function summarize(src: Pick<ActivitySource, "agents" | "tasks" | "approvals">, seenAt: number, now: number): Summary {
  const running = shownAgents(src.agents).filter((a) => BUSY_AGENT.has(a.status)).length;
  const pending = Object.values(src.approvals).filter((a) => a.status === "pending");
  const asked = new Set(pending.map((a) => a.task_id));
  const stopped = Object.values(src.tasks).filter((t) => t.status === "waiting_approval" && !asked.has(t.id)).length;
  const waiting = pending.length + stopped;
  const failed = unseenFailures(src.tasks, seenAt, now).length;
  const tone: Tone = waiting > 0 ? "waiting" : failed > 0 ? "failed" : running > 0 ? "running" : "idle";
  return { tone, running, waiting, failed };
}

/** A task that is part of the work now: started and not finished, or in line for a free agent. */
function isLive(t: ActivityTask): boolean {
  if (t.status === "created") return t.status_reason === "waiting_for_agent";
  return !TERMINAL.has(t.status);
}

function stateOf(t: ActivityTask, agent: ActivityAgent | undefined, asking: Set<string>, waitsFor: string[]): NodeState {
  if (t.status === "waiting_approval" || (asking.has(t.id) && !TERMINAL.has(t.status))) return "needsOwner";
  if (t.status === "completed") return "done";
  if (t.status === "failed") return "failed";
  if (t.status === "cancelled") return "cancelled";
  if (t.status === "queued" || t.status === "created") return waitsFor.length > 0 ? "blocked" : "queued";
  if (agent?.status === "paused") return "paused";
  if (t.status === "waiting" && waitsFor.length > 0) return "blocked";
  return "running";
}

/**
 * The work now as a forest: each live task that is not part of another live task is a root;
 * under it all its sub-tasks (finished ones too, so «3 of 5» is visible), with whom each one
 * waits for. A task replaced by a retry is left out. Newest roots first.
 */
export function workTree(src: ActivitySource): WorkNode[] {
  const all = Object.values(src.tasks);
  const asking = pendingTaskIds(src.approvals);
  const replaced = new Set(all.map((t) => t.retry_of_id).filter(Boolean));
  const children = new Map<string, ActivityTask[]>();
  for (const t of all) {
    if (!t.parent_task_id || replaced.has(t.id)) continue;
    const list = children.get(t.parent_task_id) ?? [];
    list.push(t);
    children.set(t.parent_task_id, list);
  }
  // Parts of one plan are created in one transaction (same time): then by title, «Part 2» before «Part 10».
  const byTitle = (a: ActivityTask, b: ActivityTask) => a.title.localeCompare(b.title, undefined, { numeric: true });
  for (const list of children.values()) list.sort((a, b) => at(a.created_at) - at(b.created_at) || byTitle(a, b));

  const build = (t: ActivityTask, depth: number, seen: Set<string>): WorkNode => {
    seen.add(t.id);
    const agent = t.agent_id ? src.agents[t.agent_id] : undefined;
    const waitsFor = (t.depends_on ?? [])
      .map((id) => src.tasks[id])
      .filter((d): d is ActivityTask => !!d && !TERMINAL.has(d.status))
      .map((d) => cleanActivity(d.title, { words: 6, chars: 40 }) ?? "…");
    const kids = children.get(t.id) ?? [];
    const message = t.run_id ? src.lastMessage[t.run_id] : undefined;
    const run = t.run_id ? src.runs[t.run_id] : undefined;
    const live = isLive(t);
    return {
      task: t,
      agent,
      state: stateOf(t, agent, asking, waitsFor),
      activity: live ? cleanActivity(message?.text, { words: 10, chars: 80 }) : null,
      percent: taskPercent(t, kids),
      step: live ? Math.max(0, Math.floor(Math.max(message?.step ?? 0, run?.steps ?? 0))) : 0,
      waitsFor,
      since: at(t.started_at ?? t.created_at),
      until: live ? null : endedAt(t),
      children:
        depth + 1 >= MAX_DEPTH ? [] : kids.filter((k) => !seen.has(k.id)).map((k) => build(k, depth + 1, seen)),
    };
  };

  const liveIds = new Set(all.filter(isLive).map((t) => t.id));
  const roots = all
    .filter((t) => liveIds.has(t.id) && !replaced.has(t.id) && !(t.parent_task_id && liveIds.has(t.parent_task_id)))
    .sort((a, b) => at(b.created_at) - at(a.created_at));
  const seen = new Set<string>();
  return roots.filter((t) => !seen.has(t.id)).map((t) => build(t, 0, seen));
}

/** "3 min", "1 h 5 min" — how long, in whole minutes (under a minute: "<1 min"). */
export function minutesOf(ms: number): { h: number; m: number } {
  const total = Math.max(0, Math.floor(ms / 60_000));
  return { h: Math.floor(total / 60), m: total % 60 };
}

/** One agent in words: free, at work, waiting for the owner, or stopped by an error. */
export type AgentState = "free" | "working" | "needsYou" | "failed";

export interface AgentNow {
  agent: ActivityAgent;
  state: AgentState;
  /** paused by the owner (a kind of «ждёт вас»: it goes on only when resumed) */
  paused: boolean;
  /** the task it holds now; when it failed, the task that failed */
  task: ActivityTask | undefined;
  /** a few words of its latest message while the task runs */
  lastStep: string | null;
  /** the run's step, 0 = unknown */
  step: number;
}

const byNewest = (a: ActivityTask, b: ActivityTask) => endedAt(b) - endedAt(a);

/**
 * What one agent is doing, for the agents page and the chip's panel. Only reads the backend's
 * state: the agent's status, the task it holds, pending approvals and its run's latest message.
 */
export function agentNow(src: ActivitySource, agent: ActivityAgent): AgentNow {
  const own = Object.values(src.tasks).filter((t) => t.agent_id === agent.id);
  const held = agent.current_task_id ? src.tasks[agent.current_task_id] : undefined;
  const task = held ?? own.filter(isLive).sort(byNewest)[0];
  const asking = Object.values(src.approvals).some((a) => a.status === "pending" && a.agent_id === agent.id);
  const paused = agent.status === "paused";
  let state: AgentState;
  if (asking || paused || task?.status === "waiting_approval") state = "needsYou";
  else if (agent.status === "failed") state = "failed";
  else if (BUSY_AGENT.has(agent.status) || (task && isLive(task))) state = "working";
  else state = "free";
  const failedTask = state === "failed" && !task ? own.filter((t) => t.status === "failed").sort(byNewest)[0] : undefined;
  const live = task && isLive(task) ? task : undefined;
  const message = live?.run_id ? src.lastMessage[live.run_id] : undefined;
  const run = live?.run_id ? src.runs[live.run_id] : undefined;
  return {
    agent,
    state,
    paused,
    task: task ?? failedTask,
    lastStep: live ? cleanActivity(message?.text, { words: 12, chars: 90 }) : null,
    step: live ? Math.max(0, Math.floor(Math.max(message?.step ?? 0, run?.steps ?? 0))) : 0,
  };
}
