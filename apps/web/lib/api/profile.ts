import type {
  ProfileBlockOut,
  ProfileOut,
  ProfileRevisionOut,
} from "@moloko/shared-types";

import { api } from "./client";

export const profileKeys = {
  all: ["profile"] as const,
  revisions: (key: string) => ["profile", "revisions", key] as const,
};

export const getProfile = (signal?: AbortSignal) =>
  api.request<ProfileOut>("/profile", { signal });
export const updateProfileBlock = (
  key: string,
  body: { content?: string; locked?: boolean },
) => api.request<ProfileBlockOut>(`/profile/${key}`, { method: "PATCH", body });
export const profileRevisions = (key: string, signal?: AbortSignal) =>
  api.request<ProfileRevisionOut[]>(`/profile/${key}/revisions`, { signal });
export const restoreProfileBlock = (key: string, revision: number) =>
  api.request<ProfileBlockOut>(`/profile/${key}/restore`, {
    method: "POST",
    body: { revision },
  });
/** moloko rewrites the unlocked blocks from your current facts now. */
export const rewriteProfile = () =>
  api.request<ProfileOut>("/profile/rewrite", { method: "POST" });
