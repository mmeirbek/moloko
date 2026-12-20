import type {
  AgentModelUpdate,
  AgentOut,
  AgentRunRequest,
  EventOut,
  StartedRun,
  StopAllResult,
  StorageStatus,
  SystemLimits,
  SystemState,
  TaskCostOut,
  TaskCreate,
  TaskDetail,
  TaskFileOut,
  TaskOut,
  TaskPage,
  TaskUpdate,
  TurnOut,
  CheckpointFileOut,
  CheckpointOut,
  CheckpointPatchOut,
} from "@moloko/shared-types";

import { api, type UploadOptions } from "./client";

export const agentKeys = {
  all: ["agents"] as const,
  detail: (id: string) => ["agents", id] as const,
  tasks: (id: string) => ["tasks", "agent", id] as const,
  taskPages: (id: string) => ["tasks", "agent-pages", id] as const,
};
export const taskKeys = {
  all: ["tasks"] as const,
  list: (filter: string, q: string, agentId = "") => ["tasks", "list", filter, q, agentId] as const,
  detail: (id: string) => ["tasks", "detail", id] as const,
  events: (id: string) => ["tasks", "events", id] as const,
  turns: (id: string) => ["tasks", "turns", id] as const,
  cost: (id: string) => ["tasks", "cost", id] as const,
  checkpoints: (id: string) => ["tasks", "checkpoints", id] as const,
  checkpointFiles: (id: string, checkpointId: string) => ["tasks", "checkpoints", id, checkpointId] as const,
  checkpointPatch: (id: string, checkpointId: string, path: string) =>
    ["tasks", "checkpoints", id, checkpointId, path] as const,
};
export const systemStateKey = ["system", "state"] as const;
export const systemLimitsKey = ["system", "limits"] as const;
export const storageKey = ["system", "storage"] as const;

export const listAgents = (signal?: AbortSignal) => api.request<AgentOut[]>("/agents", { signal });
export const getAgent = (id: string, signal?: AbortSignal) => api.request<AgentOut>(`/agents/${id}`, { signal });
/** The model the agent works with: one of its own CLI's models (null = the first enabled one). */
export const setAgentModel = (id: string, body: AgentModelUpdate) =>
  api.request<AgentOut>(`/agents/${id}`, { method: "PATCH", body });
export const runAgent = (id: string, body: AgentRunRequest) =>
  api.request<StartedRun>(`/agents/${id}/run`, { method: "POST", body });
/** Take back a «больше не спрашивать»: this kind of action needs approval again. */
export const removeStandingApproval = (agentId: string, ruleId: string) =>
  api.request<AgentOut>(`/agents/${agentId}/standing-approvals/${ruleId}`, { method: "DELETE" });
export const agentAction = (id: string, action: "pause" | "resume" | "stop") =>
  api.request<AgentOut>(`/agents/${id}/${action}`, { method: "POST" });

export const TASK_PAGE = 50;

/** One page of tasks (newest first); pass the previous page's `next_cursor` for the next one. */
export function listTasks(filter: string, q: string, cursor: string | null, signal?: AbortSignal, agentId = "") {
  const params = new URLSearchParams({ status: filter, limit: String(TASK_PAGE) });
  if (q) params.set("q", q);
  if (agentId) params.set("agent_id", agentId);
  if (cursor) params.set("cursor", cursor);
  return api.request<TaskPage>(`/tasks?${params}`, { signal });
}
/** Task history of one agent (newest first), page by page. */
export function listAgentTasks(agentId: string, cursor: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams({ status: "all", agent_id: agentId, limit: String(TASK_PAGE) });
  if (cursor) params.set("cursor", cursor);
  return api.request<TaskPage>(`/tasks?${params}`, { signal });
}
export const getTask = (id: string, signal?: AbortSignal) => api.request<TaskDetail>(`/tasks/${id}`, { signal });
export const taskEvents = (id: string, signal?: AbortSignal) =>
  api.request<EventOut[]>(`/tasks/${id}/events`, { signal });
/** The turns of the task's run (sprint 22): one per model call or agent-CLI turn. */
export const taskTurns = (id: string, signal?: AbortSignal) =>
  api.request<TurnOut[]>(`/tasks/${id}/turns`, { signal });
/** What the task's run cost so far (the usage ledger, the same rows as Settings → Costs). */
export const taskCost = (id: string, signal?: AbortSignal) =>
  api.request<TaskCostOut>(`/tasks/${id}/cost`, { signal });
/** Git checkpoints of the task's workspace (sprint 22), oldest first. */
export const taskCheckpoints = (id: string, signal?: AbortSignal) =>
  api.request<CheckpointOut[]>(`/tasks/${id}/checkpoints`, { signal });
export const checkpointFiles = (id: string, checkpointId: string, signal?: AbortSignal) =>
  api.request<CheckpointFileOut[]>(`/tasks/${id}/checkpoints/${checkpointId}/files`, { signal });
export const checkpointPatch = (id: string, checkpointId: string, path: string, signal?: AbortSignal) =>
  api.request<CheckpointPatchOut>(
    `/tasks/${id}/checkpoints/${checkpointId}/patch?${new URLSearchParams({ path })}`,
    { signal },
  );
/** Put the workspace back to a checkpoint; the state before is kept as a checkpoint too. */
export const revertCheckpoint = (id: string, checkpointId: string) =>
  api.request<CheckpointOut | null>(`/tasks/${id}/checkpoints/${checkpointId}/revert`, { method: "POST" });
export const createTask = (body: TaskCreate) => api.request<TaskOut>("/tasks", { method: "POST", body });
export const updateTask = (id: string, body: TaskUpdate) =>
  api.request<TaskOut>(`/tasks/${id}`, { method: "PATCH", body });
export const cancelTask = (id: string) => api.request<TaskOut>(`/tasks/${id}/cancel`, { method: "POST" });
export const retryTask = (id: string) => api.request<TaskOut>(`/tasks/${id}/retry`, { method: "POST" });
/** A new attempt that starts from where the stopped task stopped (optional instruction from the owner). */
export const continueTask = (id: string, instruction?: string, pictures: string[] = []) =>
  api.request<TaskOut>(`/tasks/${id}/continue`, { method: "POST", body: { instruction: instruction || null, pictures } });
/** Write to the agent while it works: it reads the message before its next step. `pictures`:
 *  photos already sent to the task (their inbox/ paths) that go to its model with the message. */
export const messageTaskAgent = (id: string, text: string, pictures: string[] = []) =>
  api.request<TaskOut>(`/tasks/${id}/message`, { method: "POST", body: { text, pictures } });
/** A file for the task's agents: saved in the task's folder (inbox/); the next message names it. */
export function uploadTaskFile(id: string, file: File, opts: UploadOptions = {}): Promise<TaskFileOut> {
  const form = new FormData();
  form.append("file", file, file.name);
  return api.upload<TaskFileOut>(`/tasks/${id}/files`, form, opts);
}

export const systemLimits = (signal?: AbortSignal) => api.request<SystemLimits>("/system/limits", { signal });
export const systemStorage = (signal?: AbortSignal) => api.request<StorageStatus>("/system/storage", { signal });
export const systemState = (signal?: AbortSignal) => api.request<SystemState>("/system/state", { signal });
export const stopAll = () => api.request<StopAllResult>("/system/stop-all", { method: "POST" });
export const startEngine = () => api.request<SystemState>("/system/start", { method: "POST" });
