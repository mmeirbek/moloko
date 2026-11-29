import type { OutreachOut, OutreachRunOut, OutreachSettings } from "@moloko/shared-types";

import { api } from "./client";

export const outreachKeys = { all: ["outreach"] as const };

export const getOutreach = (signal?: AbortSignal) => api.request<OutreachOut>("/outreach", { signal });
export const saveOutreach = (body: OutreachSettings) =>
  api.request<OutreachOut>("/outreach/settings", { method: "PUT", body });
export const checkNow = () => api.request<OutreachRunOut>("/outreach/check-now", { method: "POST" });
export const digestNow = () => api.request<OutreachRunOut>("/outreach/digest-now", { method: "POST" });
export const connectTelegram = (token: string) =>
  api.request<OutreachOut>("/outreach/telegram", { method: "PUT", body: { token } });
export const disconnectTelegram = () => api.request<void>("/outreach/telegram", { method: "DELETE" });
