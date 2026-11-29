import type { TaskOut } from "@moloko/shared-types";

import { api } from "./client";

export const codingKeys = { gate: ["coding", "spec-gate"] as const };

export const approvePlan = (taskId: string) => api.request<TaskOut>(`/tasks/${taskId}/plan/approve`, { method: "POST" });
export const rejectPlan = (taskId: string, feedback: string) =>
  api.request<TaskOut>(`/tasks/${taskId}/plan/reject`, { method: "POST", body: { feedback } });
export const getSpecGate = (signal?: AbortSignal) =>
  api.request<{ enabled: boolean; available: boolean }>("/coding/spec-gate", { signal });
export const setSpecGate = (enabled: boolean) =>
  api.request<{ enabled: boolean; available: boolean }>("/coding/spec-gate", { method: "PUT", body: { enabled } });
