import type { ArtifactOut, ArtifactVersionOut } from "@moloko/shared-types";

import { api } from "./client";
import { API_BASE } from "./config";

export interface ArtifactFilter {
  archived?: boolean;
  taskId?: string;
  conversationId?: string;
}

export const artifactKeys = {
  all: ["artifacts"] as const,
  list: (filter: ArtifactFilter) => ["artifacts", "list", filter] as const,
  detail: (id: string) => ["artifacts", "detail", id] as const,
  version: (id: string, version: number) => ["artifacts", "version", id, version] as const,
};

export function listArtifacts(filter: ArtifactFilter, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (filter.archived) params.set("archived", "true");
  if (filter.taskId) params.set("task_id", filter.taskId);
  if (filter.conversationId) params.set("conversation_id", filter.conversationId);
  const query = params.size ? `?${params}` : "";
  return api.request<ArtifactOut[]>(`/artifacts${query}`, { signal });
}

export const getArtifact = (id: string, signal?: AbortSignal) => api.request<ArtifactOut>(`/artifacts/${id}`, { signal });
export const getArtifactVersion = (id: string, version: number, signal?: AbortSignal) =>
  api.request<ArtifactVersionOut>(`/artifacts/${id}/versions/${version}`, { signal });
export const archiveArtifact = (id: string) => api.request<ArtifactOut>(`/artifacts/${id}/archive`, { method: "POST" });
export const restoreArtifact = (id: string) => api.request<ArtifactOut>(`/artifacts/${id}/restore`, { method: "POST" });

/** The version as a document for the sandboxed frame (the server adds a strict CSP). */
export const artifactViewUrl = (id: string, version: number) => `${API_BASE}/artifacts/${id}/versions/${version}/view`;
