import type { SkillDraft, SkillOut, TokenCreated, TokenOut } from "@moloko/shared-types";

import { api } from "./client";

export const ideKeys = { tokens: ["ide", "tokens"] as const, skills: ["ide", "skills"] as const };

export const listTokens = (signal?: AbortSignal) => api.request<TokenOut[]>("/tokens", { signal });
export const createToken = (name: string) => api.request<TokenCreated>("/tokens", { method: "POST", body: { name } });
export const revokeToken = (id: string) => api.request<void>(`/tokens/${id}`, { method: "DELETE" });

export const listSkills = (signal?: AbortSignal) => api.request<SkillOut[]>("/skills", { signal });
export const importSkill = (markdown: string, source_ref?: string) =>
  api.request<SkillOut>("/skills", { method: "POST", body: { markdown, source_ref: source_ref || null } });
export const updateSkill = (id: string, body: { enabled?: boolean; description?: string; body?: string }) =>
  api.request<SkillOut>(`/skills/${id}`, { method: "PATCH", body });
export const deleteSkill = (id: string) => api.request<void>(`/skills/${id}`, { method: "DELETE" });
export const draftSkillFromTask = (taskId: string) =>
  api.request<SkillDraft>(`/skills/draft-from-task/${taskId}`, { method: "POST" });

/** A draft from a task page waits here until the Skills card picks it up. */
export const SKILL_DRAFT_KEY = "moloko.skillDraft";
