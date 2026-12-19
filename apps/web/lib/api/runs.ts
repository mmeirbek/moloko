import type { RunCreate, RunOut, RunTree, StartedRun } from "@moloko/shared-types";

import { api } from "./client";

// Under the "tasks" prefix so task/agent events refresh them too.
export const runKeys = {
  list: ["tasks", "runs"] as const,
  tree: (id: string) => ["tasks", "runs", id] as const,
};

export const listRuns = (signal?: AbortSignal) => api.request<RunOut[]>("/runs?limit=20", { signal });
export const getRunTree = (id: string, signal?: AbortSignal) => api.request<RunTree>(`/runs/${id}`, { signal });
export const startRun = (body: RunCreate) => api.request<StartedRun>("/runs", { method: "POST", body });
/** The message (and the files uploaded for it) to the agents: the photos go to their models too. */
/** The message goes to the agents in this chat: the Orchestrator, or `agentId` («@Кодер …»). */
export const handOff = (chatId: string, content: string, attachmentIds: string[] = [], agentId?: string) =>
  api.request<StartedRun>(`/chats/${chatId}/handoff`, {
    method: "POST",
    body: { content, attachment_ids: attachmentIds, ...(agentId ? { agent_id: agentId } : {}) },
  });
