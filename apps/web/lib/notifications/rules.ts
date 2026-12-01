import type { EventEnvelope } from "@moloko/shared-types";

import { approvalOp, ownerQuestion, resultSummary, shortText, TASK_IN_TITLE_MAX } from "./text";

export type NotificationKind = "approval" | "taskDone" | "taskFailed" | "budget" | "moloko";
export type NotificationPrefs = Record<NotificationKind, boolean> & { system: boolean; push: boolean };

export const DEFAULT_PREFS: NotificationPrefs = {
  approval: true,
  taskDone: true,
  taskFailed: true,
  budget: true,
  moloko: true,
  system: false,
  push: false,
};
const KEY = "moloko.notifications";
const MAX_AGE_MS = 15 * 60_000; // replayed events older than this are not announced

export function loadPrefs(): NotificationPrefs {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<NotificationPrefs>) } : DEFAULT_PREFS;
  } catch {
    return DEFAULT_PREFS;
  }
}

export function savePrefs(prefs: NotificationPrefs): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(prefs));
  } catch {
    /* private mode: preferences just don't persist */
  }
  cached = prefs;
  window.dispatchEvent(new Event(CHANGED));
}

// useSyncExternalStore plumbing (per-device preferences, also synced across tabs).
const CHANGED = "moloko:notification-prefs";
let cached: NotificationPrefs | null = null;

export function subscribePrefs(onChange: () => void): () => void {
  const handler = () => {
    cached = null;
    onChange();
  };
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", handler);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", handler);
  };
}

export function prefsSnapshot(): NotificationPrefs {
  cached ??= loadPrefs();
  return cached;
}

export interface Notice {
  kind: NotificationKind;
  key: string; // one notice per thing (dedupe across tabs/replays)
  title: string;
  url: string;
  /** i18n params */
  subject: string;
  /** The agent's name (approvals) or id (tasks: the name is looked up when shown). */
  agentName?: string;
  agentId?: string;
  /** Approvals: `notifications.ops.<key>` — what the agent asks to do, in plain words. */
  op?: { key: string; params: Record<string, string> };
  /** Notices with one tag replace each other (all approvals of one task). */
  tag?: string;
  /** Finished tasks: the short result, or the question the agent asks (title "taskQuestion"). */
  summary?: string;
  /** Study reminders: cards waiting and the current streak. */
  due?: number;
  streak?: number;
  /** The weekly review: days studied, the goal, and reviews done that week. */
  days?: number;
  goal?: number;
  reviews?: number;
}

/** Which events deserve the owner's attention. Pure: tested. */
export function noticeFor(event: EventEnvelope, now: number = Date.now()): Notice | null {
  if (event.timestamp && now - Date.parse(event.timestamp) > MAX_AGE_MS) return null;
  const p = event.payload as Record<string, unknown>;
  if (event.type === "approval.required") {
    const a = p.approval as
      | { id: string; summary: string; tool_name?: string; args?: Record<string, unknown>; agent_name?: string | null; task_id?: string }
      | undefined;
    if (!a) return null;
    return {
      kind: "approval",
      key: `approval:${a.id}`,
      title: "approval",
      subject: shortText(a.summary),
      url: "/approvals",
      agentName: a.agent_name ?? undefined,
      op: a.tool_name ? approvalOp(a.tool_name, a.args) : undefined,
      tag: a.task_id ? `approval:task:${a.task_id}` : undefined,
    };
  }
  // Sprint 18: a coding plan waits for the owner's yes.
  if (event.type === "plan.approval_required") {
    const task = p.task as { id?: string; title?: string } | undefined;
    if (!task?.id) return null;
    return {
      kind: "approval",
      key: `plan:${task.id}`,
      title: "planApproval",
      subject: shortText(String(task.title ?? "")),
      url: `/tasks/${task.id}`,
      tag: `approval:task:${task.id}`,
    };
  }
  // Sprint 14: moloko wrote first (a check-in or the morning digest).
  if (event.type === "moloko.reached_out") {
    if (!p.message_id) return null;
    return {
      kind: "moloko",
      key: `moloko:${String(p.message_id)}`,
      title: "moloko",
      subject: shortText(String(p.text ?? ""), 300),
      url: `/chat/${String(p.conversation_id ?? "")}`,
      tag: "moloko",
    };
  }
  // Sprint 19/20: the one study nudge a day — a weekly review on the chosen weekday.
  if (event.type === "learning.reminder") {
    if (!p.notification_id) return null;
    const kind = String(p.kind ?? "");
    const weekly = kind === "weekly_review";
    return {
      kind: "moloko",
      key: `learning:${String(p.notification_id)}`,
      title: weekly ? "weekly" : kind === "comeback" ? "comeback" : "learning",
      subject: "",
      url: weekly ? "/learn#week" : "/learn",
      due: Number(p.due ?? 0),
      streak: Number(p.streak ?? 0),
      days: Number(p.days_studied ?? 0),
      goal: Number(p.goal_days ?? 0),
      reviews: Number(p.reviews ?? 0),
    };
  }
  // Only a used-up budget stops agents (owner: notify when something broke).
  if (event.type === "budget.warning" && Number(p.percent ?? 0) < 100) return null;
  if (event.type === "budget.warning" && p.scope === "agent") {
    // One agent's own monthly budget.
    const percent = Number(p.percent ?? 0);
    const agentId = String(p.agent_id ?? event.agent_id ?? "");
    return {
      kind: "budget",
      key: `budget:${String(p.month)}:${agentId}:${percent}`,
      title: "budget",
      subject: `«${String(p.agent_name ?? "")}»: ${percent}% · $${String(p.spent_usd)} / $${String(p.limit_usd)}`,
      url: `/office/agents/${agentId}`,
    };
  }
  if (event.type === "budget.warning") {
    const percent = Number(p.percent ?? 0);
    return {
      kind: "budget",
      key: `budget:${String(p.month)}:${percent}`,
      title: "budget",
      subject: `${percent}% · $${String(p.spent_usd)} / $${String(p.limit_usd)}`,
      url: "/settings/costs",
    };
  }
  if (event.type === "task.completed" || event.type === "task.failed") {
    const task = p.task as
      | { id: string; title: string; parent_task_id: string | null; agent_id?: string | null; result?: string | null }
      | undefined;
    if (!task || task.parent_task_id) return null; // subtasks are part of a bigger job
    const done = event.type === "task.completed";
    const result = done ? (task.result ?? "") : "";
    const question = ownerQuestion(result);
    return {
      kind: done ? "taskDone" : "taskFailed",
      key: `task:${task.id}:${event.type}`,
      title: question ? "taskQuestion" : done ? "taskDone" : "taskFailed",
      subject: shortText(task.title, TASK_IN_TITLE_MAX),
      summary: question || resultSummary(result),
      url: `/tasks/${task.id}`,
      agentId: task.agent_id ?? event.agent_id ?? undefined,
    };
  }
  return null;
}
