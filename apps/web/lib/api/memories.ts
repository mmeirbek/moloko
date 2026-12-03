import type {
  AnswerUndoOut,
  MemoryContextOut,
  MemoryCreate,
  MemoryLearning,
  MemoryOut,
  MemoryRevisionOut,
  MemoryUpdate,
  MemoryUsedItemsOut,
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
  /** Under memoryKeys.all: any memory change refreshes the panels under answers too. */
  used: (messageId: string) => ["memories", "used", messageId] as const,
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

/** «Что я использовал»: the facts, episodes and help rules an answer used, as they are now. */
export const memoryUsed = (messageId: string, signal?: AbortSignal) =>
  api.request<MemoryUsedItemsOut>(`/messages/${messageId}/memory-used`, { signal });
/** «Неверно»: closes the fact; with `content` (the owner's words) a new fact replaces it. */
export const markWrong = (id: string, content?: string) =>
  api.request<MemoryOut>(`/memories/${id}/wrong`, { method: "POST", body: content ? { content } : {} });
/** Undo every memory change the chat made in this answer, all or none. */
export const undoAnswerMemory = (messageId: string) =>
  api.request<AnswerUndoOut>(`/messages/${messageId}/memory-undo`, { method: "POST" });
