import type { EpisodeOut, EpisodeUpdate } from "@moloko/shared-types";

import { api } from "./client";

export const episodeKeys = {
  all: ["episodes"] as const,
};

export const listEpisodes = (signal?: AbortSignal) => api.request<EpisodeOut[]>("/episodes", { signal });
export const updateEpisode = (id: string, body: EpisodeUpdate) =>
  api.request<EpisodeOut>(`/episodes/${id}`, { method: "PATCH", body });
export const deleteEpisode = (id: string) => api.request<void>(`/episodes/${id}`, { method: "DELETE" });
