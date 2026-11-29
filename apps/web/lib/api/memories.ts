import type {
  MemoryContextOut,
  MemoryCreate,
  MemoryLearning,
  MemoryOut,
  MemoryRevisionOut,
  MemoryUpdate,
} from "@moloko/shared-types";

import { api } from "./client";

export type MemoryScope = { agentId: string } | { shared: true };

export const memoryKeys = {
  all: ["memories"] as const,
  list: (scope: MemoryScope, includePast = false) =>
    ["memories", "list", "agentId" in scope ? scope.agentId : "shared", includePast] as const,
  learning: ["memories", "learning"] as const,
  revisions: (id: string) => ["memories", "revisions", id] as const,
  context: (agentId: string) => ["memories", "context", agentId] as const,
};

export function listMemories(scope: MemoryScope, signal?: AbortSignal, includePast = false) {
  const params = new URLSearchParams("agentId" in scope ? { agent_id: scope.agentId } : { shared: "true" });
  if (includePast) params.set("include_past", "true");
  return api.request<MemoryOut[]>(`/memories?${params}`, { signal });
}
export const createMemory = (body: MemoryCreate) => api.request<MemoryOut>("/memories", { method: "POST", body });
export const updateMemory = (id: string, body: MemoryUpdate) =>
  api.request<MemoryOut>(`/memories/${id}`, { method: "PATCH", body });
export const deleteMemory = (id: string) => api.request<void>(`/memories/${id}`, { method: "DELETE" });
export const memoryRevisions = (id: string, signal?: AbortSignal) =>
  api.request<MemoryRevisionOut[]>(`/memories/${id}/revisions`, { signal });
export const agentMemoryContext = (agentId: string, signal?: AbortSignal) =>
  api.request<MemoryContextOut>(`/agents/${agentId}/memory-context`, { signal });
/** Undo what moloko learned: the fact it replaced (if any) is current again. */
export const undoLearned = (id: string) => api.request<MemoryOut | null>(`/memories/${id}/undo`, { method: "POST" });
export const getLearning = (signal?: AbortSignal) => api.request<MemoryLearning>("/memories/learning", { signal });
export const setLearning = (enabled: boolean) =>
  api.request<MemoryLearning>("/memories/learning", { method: "PUT", body: { enabled } });
