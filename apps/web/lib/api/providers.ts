import type {
  ClaudeCodeStatusOut,
  CodexStatusOut,
  FreeProviderOut,
  ModelCreate,
  ModelOut,
  ModelUpdate,
  ProviderCreate,
  ProviderOut,
  ProviderTestResult,
  ProviderUpdate,
  SyncModelsResult,
} from "@moloko/shared-types";

import { api } from "./client";

export const providerKeys = {
  kinds: ["providers", "kinds"] as const,
  list: ["providers"] as const,
  models: ["models", "all"] as const,
  free: ["providers", "free"] as const,
  codex: ["codex", "status"] as const,
  claudeCode: ["claude-code", "status"] as const,
  policy: ["providers", "policy"] as const,
};

/** Whether paid API keys (Anthropic, the official OpenAI API) may be used on this server. */
export const getProviderPolicy = (signal?: AbortSignal) =>
  api.request<{ paid_api_keys: boolean }>("/providers/policy", { signal });

export const getProviderKinds = (signal?: AbortSignal) =>
  api.request<string[]>("/providers/kinds", { signal });
export const listProviders = (signal?: AbortSignal) =>
  api.request<ProviderOut[]>("/providers", { signal });
export const createProvider = (body: ProviderCreate) =>
  api.request<ProviderOut>("/providers", { method: "POST", body });
export const updateProvider = (id: string, body: ProviderUpdate) =>
  api.request<ProviderOut>(`/providers/${id}`, { method: "PATCH", body });
export const testProvider = (id: string) =>
  api.request<ProviderTestResult>(`/providers/${id}/test`, { method: "POST" });
export const syncModels = (id: string) =>
  api.request<SyncModelsResult>(`/providers/${id}/sync-models`, { method: "POST" });
export const listAllModels = (signal?: AbortSignal) =>
  api.request<ModelOut[]>("/models?include_disabled=true", { signal });
export const createModel = (body: ModelCreate) =>
  api.request<ModelOut>("/models", { method: "POST", body });
export const updateModel = (id: string, body: ModelUpdate) =>
  api.request<ModelOut>(`/models/${id}`, { method: "PATCH", body });

/** Platforms with a free tier of their official API: add one with the owner's own key. */
export const freeCatalog = (signal?: AbortSignal) =>
  api.request<FreeProviderOut[]>("/providers/free-catalog", { signal });

/** Codex with the owner's ChatGPT sign-in on the server (service `codex`). */
export const codexStatus = (signal?: AbortSignal) => api.request<CodexStatusOut>("/codex/status", { signal });

/**
 * Claude Code with the owner's Claude subscription on the server (service `claude-code`). The
 * sign-in happens in that container; these only read its state, check it, or sign it out.
 */
export const claudeCodeStatus = (signal?: AbortSignal) =>
  api.request<ClaudeCodeStatusOut>("/claude-code/status", { signal });
export const checkClaudeCode = () => api.request<ClaudeCodeStatusOut>("/claude-code/check", { method: "POST" });
export const logoutClaudeCode = () => api.request<ClaudeCodeStatusOut>("/claude-code/logout", { method: "POST" });
