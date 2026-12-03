import type {
  FeedbackIn,
  FeedbackResult,
  HelpPreferenceCreate,
  HelpPreferenceOut,
  HelpPreferencesOut,
  HelpPreferenceUpdate,
} from "@moloko/shared-types";

import { api } from "./client";

/** «Как мне помогать»: 👍/👎 on answers and the rules moloko learned from them. */
export const helpKeys = { all: ["help-preferences"] as const };

export const setFeedback = (messageId: string, body: FeedbackIn) =>
  api.request<FeedbackResult>(`/messages/${messageId}/feedback`, { method: "PUT", body });
export const clearFeedback = (messageId: string) =>
  api.request<void>(`/messages/${messageId}/feedback`, { method: "DELETE" });

export const listHelpPreferences = (signal?: AbortSignal) =>
  api.request<HelpPreferencesOut>("/help-preferences", { signal });
export const createHelpPreference = (body: HelpPreferenceCreate) =>
  api.request<HelpPreferenceOut>("/help-preferences", { method: "POST", body });
export const updateHelpPreference = (id: string, body: HelpPreferenceUpdate) =>
  api.request<HelpPreferenceOut>(`/help-preferences/${id}`, { method: "PATCH", body });
export const deleteHelpPreference = (id: string) =>
  api.request<void>(`/help-preferences/${id}`, { method: "DELETE" });
export const decideHelpPreference = (id: string, accept: boolean) =>
  api.request<HelpPreferenceOut>(`/help-preferences/${id}/${accept ? "accept" : "reject"}`, {
    method: "POST",
  });
