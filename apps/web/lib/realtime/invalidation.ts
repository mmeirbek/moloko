import type { EventEnvelope } from "@moloko/shared-types";
import type { QueryKey } from "@tanstack/react-query";

import { agentKeys, systemStateKey, taskKeys } from "@/lib/api/agents";
import { artifactKeys } from "@/lib/api/artifacts";
import { chatKeys } from "@/lib/api/chat";
import { chessKeys } from "@/lib/api/chess";
import { costKeys } from "@/lib/api/costs";
import { memoryKeys } from "@/lib/api/memories";
import { scheduleKeys } from "@/lib/api/schedules";
import { toolingKeys } from "@/lib/api/tooling";
import { videoKeys } from "@/lib/api/videos";

/** True for a cached query the event made stale. */
export type StaleFilter = (queryKey: QueryKey) => boolean;

const under = (prefix: QueryKey, key: QueryKey) => prefix.every((part, i) => key[i] === part);

/** The queries under `prefix` (react-query's own partial key match). */
export const stalePrefix =
  (prefix: QueryKey): StaleFilter =>
  (key) =>
    under(prefix, key);

/** What a running task sends on every step. Its status and the lists it is in stay the same. */
const STEP_EVENTS = new Set(["turn.updated", "agent.codex_step", "agent.message", "workspace.files_changed", "workspace.checkpoint"]);

function isStep(e: EventEnvelope): boolean {
  if (!e.task_id) return false;
  if (STEP_EVENTS.has(e.type)) return true;
  // A progress tick (engine.raise_task_progress) or a new checklist (services/task_plan.py); the
  // live store already shows them.
  const p = e.payload;
  return e.type === "task.updated" && ("progress" in p || "checklist" in p) && !("new_status" in p) && !("reason" in p);
}

/**
 * The queries an event makes stale, or null for none. A step of a busy run refreshes only the
 * queries of its own task and run (keyed by their ids under "tasks"), not every task list;
 * anything that may change a status or a list refreshes the whole "tasks" tree. After a gap the
 * resync snapshot refreshes everything (provider.tsx).
 */
export function staleFilter(e: EventEnvelope): StaleFilter | null {
  const type: string = e.type;
  const prefixes: QueryKey[] = [];
  let scoped: StaleFilter | null = null;

  if (isStep(e)) {
    const ids = [e.task_id, e.run_id].filter((id): id is string => !!id);
    const agentMessages = type === "agent.message" && e.agent_id ? ["tasks", "agent-messages", e.agent_id] : null;
    scoped = (key) =>
      key[0] === taskKeys.all[0] && (ids.some((id) => key.includes(id)) || (!!agentMessages && under(agentMessages, key)));
  } else if (type.startsWith("task.") || type.startsWith("turn.") || type.startsWith("workspace.") || type.startsWith("agent.task_") || type === "agent.message") {
    prefixes.push(taskKeys.all, systemStateKey);
  }
  if (type.startsWith("agent.") && type !== "agent.message" && type !== "agent.codex_step") {
    prefixes.push(agentKeys.all);
  }
  if (type.startsWith("schedule.")) prefixes.push(scheduleKeys.all);
  if (type.startsWith("video.")) {
    // Render progress and project changes (also from the video agent and other devices).
    prefixes.push(videoKeys.projects, videoKeys.lists);
  }
  // A page made or changed by an agent or the chat: the lists, the cards and the viewer.
  if (type.startsWith("artifact.")) prefixes.push(artifactKeys.all);
  if (type.startsWith("chess.")) prefixes.push(chessKeys.all);
  if (type.startsWith("approval.")) {
    // The approvals page's REST list (answered requests) and the task's tool calls.
    prefixes.push(toolingKeys.approvalsAll, taskKeys.all);
  }
  if (type.startsWith("plan.")) prefixes.push(taskKeys.all, systemStateKey);
  if (type === "budget.warning") prefixes.push(costKeys.all);
  if (type === "chat.message_completed") {
    prefixes.push(chatKeys.messages(String(e.payload.conversation_id ?? "")), chatKeys.list);
  }
  if (type === "chat.summary_updated") {
    // Older messages were condensed: the chat's notice and its summary dialog.
    prefixes.push(chatKeys.detail(String(e.payload.conversation_id ?? "")));
  }
  // Changed on another device or tab: Settings → Memory and the panels under answers.
  if (type === "memory.changed") prefixes.push(memoryKeys.all);

  if (prefixes.length === 0) return scoped;
  return (key) => prefixes.some((prefix) => under(prefix, key)) || (!!scoped && scoped(key));
}
