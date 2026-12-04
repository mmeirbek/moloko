import type {
  ConversationPage,
  PlacementOut,
  PlacementUpdate,
  TaskPage,
  WorkProjectCreate,
  WorkProjectOut,
  WorkProjectUpdate,
} from "@moloko/shared-types";

import { api } from "./client";

/** Projects (#128) and the sidebar's list: chats and tasks page by page, favourites, a project's. */
export const projectKeys = {
  all: ["projects"] as const,
};

/** Under `["chats"]` and `["tasks"]`: what already refreshes those lists refreshes these too. */
export const feedKeys = {
  chats: ["chats", "feed"] as const,
  tasks: ["tasks", "feed"] as const,
  starredChats: ["chats", "starred"] as const,
  starredTasks: ["tasks", "starred"] as const,
  projectChats: (id: string) => ["chats", "project", id] as const,
  projectTasks: (id: string) => ["tasks", "project", id] as const,
};

export const FEED_PAGE = 30;

type Filter = { cursor?: string | null; starred?: boolean; projectId?: string; limit?: number };

function query({ cursor, starred, projectId, limit = FEED_PAGE }: Filter): URLSearchParams {
  const params = new URLSearchParams({ limit: String(limit) });
  if (cursor) params.set("cursor", cursor);
  if (starred) params.set("starred", "true");
  if (projectId) params.set("project_id", projectId);
  return params;
}

export function chatPage(filter: Filter, signal?: AbortSignal): Promise<ConversationPage> {
  return api.request<ConversationPage>(`/chats?${query(filter)}`, { signal });
}

export function taskPage(filter: Filter, signal?: AbortSignal): Promise<TaskPage> {
  const params = query(filter);
  params.set("status", "all");
  return api.request<TaskPage>(`/tasks?${params}`, { signal });
}

export const listProjects = (signal?: AbortSignal) => api.request<WorkProjectOut[]>("/projects", { signal });

export const createProject = (body: WorkProjectCreate) =>
  api.request<WorkProjectOut>("/projects", { method: "POST", body });

export const updateProject = (id: string, body: WorkProjectUpdate) =>
  api.request<WorkProjectOut>(`/projects/${id}`, { method: "PATCH", body });

export const deleteProject = (id: string) => api.request<void>(`/projects/${id}`, { method: "DELETE" });

export const mergeProject = (id: string, into: string) =>
  api.request<WorkProjectOut>(`/projects/${id}/merge`, { method: "POST", body: { into } });

/** Star a chat or task, or move it to a project (`project_id: null` = no project). */
export const placeItem = (kind: "chat" | "task", id: string, body: PlacementUpdate) =>
  api.request<PlacementOut>(`/projects/items/${kind}/${id}`, { method: "PATCH", body });
