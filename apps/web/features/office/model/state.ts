/**
 * Server state → what the office shows. Pure: tested. The office only renders what the server says;
 * it never decides or changes an agent's status.
 *
 * Persistent agents go `completed → idle` at once on the server (spec 8.5), so "done" is read from
 * the agent's latest task: finished a short while ago → it rests in the lounge.
 */

/** The five things the office can show. */
export type OfficeState = "needsOwner" | "working" | "paused" | "done" | "idle";

/** Where a character goes. */
export type Place = "desk" | "owner" | "lounge" | "wander";
/** What it does there (sheet frames: walk, type, read, seated; "raise" = standing, hand up). */
export type Pose = "type" | "read" | "sit" | "raise" | "stand";
export type Bubble = "needs" | "pause" | "done" | "failed" | null;

export interface Behaviour {
  place: Place;
  pose: Pose;
  bubble: Bubble;
  /** its computer screen is on */
  screen: boolean;
  /** animated (typing, reading); a paused agent holds still */
  animated: boolean;
}

/** How long a finished task keeps its agent resting in the lounge. */
export const DONE_FOR_MS = 10 * 60_000;

const BUSY = new Set(["planning", "working", "waiting", "reviewing"]);

export interface StateAgent {
  id: string;
  status: string;
  current_task_id?: string | null;
}
export interface StateTask {
  id: string;
  agent_id: string | null;
  status: string;
  completed_at?: string | null;
  updated_at?: string | null;
}
export interface StateApproval {
  agent_id: string;
  status: string;
}

export interface Facts {
  /** the agent's pending approvals (or questions) */
  approvals: number;
  /** the current task is waiting for the owner's approval */
  taskWaitsForOwner: boolean;
  /** how the agent's latest finished task ended, if it ended within DONE_FOR_MS */
  recent: "completed" | "failed" | null;
}

/** The facts about one agent the office needs, read from the realtime store. */
export function factsOf(
  agent: StateAgent,
  tasks: Record<string, StateTask>,
  approvals: Record<string, StateApproval>,
  now: number,
): Facts {
  let pending = 0;
  for (const a of Object.values(approvals)) if (a.agent_id === agent.id && a.status === "pending") pending++;
  const current = agent.current_task_id ? tasks[agent.current_task_id] : undefined;
  let latest: StateTask | undefined;
  let latestAt = -Infinity;
  for (const t of Object.values(tasks)) {
    if (t.agent_id !== agent.id || (t.status !== "completed" && t.status !== "failed")) continue;
    const at = Date.parse(t.completed_at ?? t.updated_at ?? "");
    if (Number.isFinite(at) && at > latestAt) {
      latest = t;
      latestAt = at;
    }
  }
  const recent = latest && now - latestAt < DONE_FOR_MS ? (latest.status as "completed" | "failed") : null;
  return { approvals: pending, taskWaitsForOwner: current?.status === "waiting_approval", recent };
}

/** The office state: the owner first, then work, then rest. */
export function officeStateOf(status: string, facts: Facts): OfficeState {
  if (facts.approvals > 0 || facts.taskWaitsForOwner) return "needsOwner";
  if (status === "paused") return "paused";
  if (BUSY.has(status)) return "working";
  if (status === "completed" || status === "failed") return "done";
  if (facts.recent) return "done";
  return "idle";
}

/** The status says whether a finished agent's last task failed (red mark instead of a check). */
export function failedLately(status: string, facts: Facts): boolean {
  return status === "failed" || (status !== "completed" && facts.recent === "failed");
}

/** Office state → behaviour. Reviewing reads a sheet of paper at the desk instead of typing. */
export function behaviourFor(state: OfficeState, opts: { reviewing?: boolean; failed?: boolean } = {}): Behaviour {
  switch (state) {
    case "needsOwner":
      return { place: "owner", pose: "raise", bubble: "needs", screen: true, animated: true };
    case "working":
      return { place: "desk", pose: opts.reviewing ? "read" : "type", bubble: null, screen: true, animated: true };
    case "paused":
      return { place: "desk", pose: "sit", bubble: "pause", screen: false, animated: false };
    case "done":
      return { place: "lounge", pose: "sit", bubble: opts.failed ? "failed" : "done", screen: false, animated: true };
    case "idle":
      return { place: "wander", pose: "stand", bubble: null, screen: false, animated: true };
  }
}

/** Order for lists: who needs the owner first. */
export const STATE_ORDER: Record<OfficeState, number> = { needsOwner: 0, working: 1, paused: 2, done: 3, idle: 4 };
