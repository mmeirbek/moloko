import type {
  PlannerBlock,
  PlannerBlockCreate,
  PlannerBlockUpdate,
  PlannerDays,
  PlannerHabit,
  PlannerHabitCreate,
  PlannerHabitDay,
  PlannerHabitUpdate,
  PlannerNote,
  PlannerNoteIn,
  PlannerRitualRun,
  PlannerRituals,
  PlannerRitualsOut,
  PlannerRoutine,
  PlannerRoutineUpdate,
} from "@moloko/shared-types";

import { api } from "./client";

export const plannerKeys = {
  all: ["planner"] as const,
  days: (start: string, count: number) => ["planner", "days", start, count] as const,
  routines: ["planner", "routines"] as const,
  habits: ["planner", "habits"] as const,
  rituals: ["planner", "rituals"] as const,
};

const P = "/planner";

export const getDays = (start: string | null, count: number, signal?: AbortSignal) =>
  api.request<PlannerDays>(`${P}/days?count=${count}${start ? `&start=${start}` : ""}`, { signal });
export const createBlock = (body: PlannerBlockCreate) =>
  api.request<PlannerBlock>(`${P}/blocks`, { method: "POST", body });
export const updateBlock = (id: string, body: PlannerBlockUpdate) =>
  api.request<PlannerBlock>(`${P}/blocks/${id}`, { method: "PATCH", body });
export const deleteBlock = (id: string) => api.request<void>(`${P}/blocks/${id}`, { method: "DELETE" });

export const listRoutines = (signal?: AbortSignal) => api.request<PlannerRoutine[]>(`${P}/routines`, { signal });
export const updateRoutine = (id: string, body: PlannerRoutineUpdate) =>
  api.request<PlannerRoutine>(`${P}/routines/${id}`, { method: "PATCH", body });
export const deleteRoutine = (id: string) => api.request<void>(`${P}/routines/${id}`, { method: "DELETE" });

export const listHabits = (signal?: AbortSignal) => api.request<PlannerHabit[]>(`${P}/habits`, { signal });
export const createHabit = (body: PlannerHabitCreate) =>
  api.request<PlannerHabit>(`${P}/habits`, { method: "POST", body });
export const updateHabit = (id: string, body: PlannerHabitUpdate) =>
  api.request<PlannerHabit>(`${P}/habits/${id}`, { method: "PATCH", body });
export const deleteHabit = (id: string) => api.request<void>(`${P}/habits/${id}`, { method: "DELETE" });
export const checkHabit = (id: string, day: string, count: number) =>
  api.request<PlannerHabitDay>(`${P}/habits/${id}/days/${day}`, { method: "PUT", body: { count } });

export const putNote = (day: string, body: PlannerNoteIn) =>
  api.request<PlannerNote>(`${P}/notes/${day}`, { method: "PUT", body });

export const getRituals = (signal?: AbortSignal) => api.request<PlannerRitualsOut>(`${P}/rituals`, { signal });
export const putRituals = (body: PlannerRituals) =>
  api.request<PlannerRitualsOut>(`${P}/rituals`, { method: "PUT", body });
export const ritualNow = (kind: "morning" | "evening") =>
  api.request<PlannerRitualRun>(`${P}/rituals/${kind}/now`, { method: "POST" });
