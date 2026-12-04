import type { ApprovalOut, ConversationOut, TaskOut } from "@moloko/shared-types";

import { ownerQuestion } from "@/lib/notifications/text";

/** Why a task waits for the owner: an approval, a question in its answer, or it broke. */
export type WaitReason = "approval" | "question" | "failed";

export type WorkItem =
  | { kind: "task"; task: TaskOut; at: string; reason?: WaitReason }
  | { kind: "chat"; chat: ConversationOut; at: string };

export interface WorkGroups {
  /** Starred by the owner (#128), whatever their age. */
  starred: WorkItem[];
  waiting: WorkItem[];
  active: WorkItem[];
  /** Everything else, newest first (the sidebar splits it by date). */
  recent: WorkItem[];
}

const ACTIVE = new Set(["queued", "running", "waiting", "waiting_approval"]);
/** A question or a failure stops waiting for the owner after this long (they let it be). */
export const WAIT_WINDOW_MS = 3 * 24 * 3600_000;

const taskTime = (t: TaskOut) => t.completed_at ?? t.updated_at ?? t.created_at;
const unique = <T extends { id: string }>(rows: T[]) => [...new Map(rows.map((r) => [r.id, r])).values()];

/**
 * The owner's work in one list, like ChatGPT's and Claude's sidebar: what waits for them and
 * what is under way stay on top (so they are never lost), then the favourites, then chats and
 * finished tasks together, newest first. Only top-level tasks; an attempt that was continued
 * or started over is replaced by the newer one; a task handed off from a chat is that chat.
 * Rows may come twice (a page and the favourites): each is shown once. Pure: tested.
 */
export function groupWork(
  tasks: TaskOut[],
  chats: ConversationOut[],
  approvals: ApprovalOut[],
  now: number = Date.now(),
): WorkGroups {
  const all = unique(tasks);
  const top = all.filter((t) => !t.parent_task_id);
  const replaced = new Set(top.map((t) => t.retry_of_id).filter(Boolean));
  // Approvals of a part count for its whole task.
  const parentOf = new Map(all.map((t) => [t.id, t.parent_task_id]));
  const asking = new Set<string>();
  for (const a of approvals) {
    if (a.status !== "pending" || !a.task_id) continue;
    let id: string | null | undefined = a.task_id;
    for (let hops = 0; id && hops < 10; hops += 1) {
      asking.add(id);
      id = parentOf.get(id);
    }
  }

  const groups: WorkGroups = { starred: [], waiting: [], active: [], recent: [] };
  for (const task of top) {
    const inLine = task.status === "created" && task.status_reason === "waiting_for_agent";
    if (replaced.has(task.id) || (task.status === "created" && !inLine)) continue;
    const at = taskTime(task);
    const fresh = now - Date.parse(at) < WAIT_WINDOW_MS;
    const reason: WaitReason | undefined =
      task.status === "waiting_approval" || (ACTIVE.has(task.status) && asking.has(task.id))
        ? "approval"
        : task.status === "failed" && fresh
          ? "failed"
          : task.status === "completed" && fresh && ownerQuestion(task.result ?? "")
            ? "question"
            : undefined;
    if (reason) groups.waiting.push({ kind: "task", task, at, reason });
    else if (ACTIVE.has(task.status) || inLine) groups.active.push({ kind: "task", task, at });
    else if (task.starred_at) groups.starred.push({ kind: "task", task, at });
    else if (typeof task.extra?.conversation_id !== "string") groups.recent.push({ kind: "task", task, at });
  }
  for (const chat of unique(chats)) {
    (chat.starred_at ? groups.starred : groups.recent).push({ kind: "chat", chat, at: chat.last_message_at });
  }
  const newest = (a: WorkItem, b: WorkItem) => Date.parse(b.at) - Date.parse(a.at);
  for (const list of Object.values(groups)) list.sort(newest);
  return groups;
}

export type DateBucket = "today" | "yesterday" | "week" | "month" | "older";
const BUCKETS: DateBucket[] = ["today", "yesterday", "week", "month", "older"];

/** Which of «Сегодня / Вчера / 7 дней / 30 дней / Раньше» a moment falls in (local days). */
export function dateBucket(at: string, now: Date): DateBucket {
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 24 * 3600_000;
  const t = Date.parse(at);
  if (t >= startOfToday) return "today";
  if (t >= startOfToday - day) return "yesterday";
  if (t >= startOfToday - 7 * day) return "week";
  if (t >= startOfToday - 30 * day) return "month";
  return "older";
}

/** The recent list split by date, in order, without empty groups. Pure: tested. */
export function byDate(items: WorkItem[], now: Date): { bucket: DateBucket; items: WorkItem[] }[] {
  const out = new Map<DateBucket, WorkItem[]>();
  for (const item of items) {
    const bucket = dateBucket(item.at, now);
    out.set(bucket, [...(out.get(bucket) ?? []), item]);
  }
  return BUCKETS.filter((b) => out.has(b)).map((bucket) => ({ bucket, items: out.get(bucket)! }));
}

/** One of the two paged lists (chats, tasks): the oldest moment loaded and whether more exist. */
export interface FeedEdge {
  oldest: number | null;
  more: boolean;
}

/**
 * Chats and tasks come page by page from two lists. Only what is newer than both lists'
 * loaded edge is shown, so a later page never slides in above rows already on screen; the
 * next page comes from the list whose edge is the newer one. Pure: tested.
 */
export function feedWindow(chats: FeedEdge, tasks: FeedEdge): { cutoff: number; next: "chats" | "tasks" | null } {
  const edge = (e: FeedEdge) => (e.more ? (e.oldest ?? Infinity) : -Infinity);
  const c = edge(chats);
  const t = edge(tasks);
  if (c === -Infinity && t === -Infinity) return { cutoff: -Infinity, next: null };
  return c >= t ? { cutoff: c, next: "chats" } : { cutoff: t, next: "tasks" };
}

/** What a row says about itself on the phone: nothing for ordinary work. */
export type WorkState = "waiting" | "failed" | "active";

export function workState(item: WorkItem, group: "waiting" | "active" | "other"): WorkState | undefined {
  if (group === "waiting") return item.kind === "task" && item.reason === "failed" ? "failed" : "waiting";
  return group === "active" ? "active" : undefined;
}
