import type {
  CardOut,
  LearningOut,
  StudySessionOut,
  StudyPreferencesOut,
  TodayOut,
  TopicOut,
  WeekOut,
  WeeklyPlanOut,
} from "@moloko/shared-types";

import { api } from "./client";

export const learningKeys = {
  all: ["learning"] as const,
  overview: ["learning", "overview"] as const,
  today: ["learning", "today"] as const,
  weekly: ["learning", "weekly"] as const,
  preferences: ["learning", "preferences"] as const,
  due: ["learning", "due"] as const,
  topics: (archived: boolean) => ["learning", "topics", archived] as const,
  cards: (topicId: string) => ["learning", "cards", topicId] as const,
};

export const getLearning = (signal?: AbortSignal) => api.request<LearningOut>("/learning", { signal });
export const getToday = (signal?: AbortSignal) => api.request<TodayOut>("/learning/today", { signal });
export const getWeek = (signal?: AbortSignal) => api.request<WeekOut>("/learning/weekly", { signal });
export const saveWeeklyPlan = (body: {
  week_start: string;
  goal_days: number;
  focus_topic_id?: string | null;
  focus_note?: string;
}) => api.request<WeeklyPlanOut>("/learning/weekly", { method: "PUT", body });
export const getStudyPreferences = (signal?: AbortSignal) =>
  api.request<StudyPreferencesOut>("/learning/preferences", { signal });
export const saveStudyPreferences = (body: {
  daily_goal_minutes?: number;
  weekly_goal_days?: number;
  reminder_time?: string;
  timezone?: string;
  quiet_start?: string;
  quiet_end?: string;
  reminders_enabled?: boolean;
  comeback_enabled?: boolean;
}) => api.request<StudyPreferencesOut>("/learning/preferences", { method: "PUT", body });
export const startStudySession = (kind: "review" | "comeback" | "mixed") =>
  api.request<StudySessionOut>("/learning/sessions", { method: "POST", body: { kind } });
export const finishStudySession = (id: string, minutes?: number) =>
  api.request<StudySessionOut>(`/learning/sessions/${id}/finish`, {
    method: "POST",
    body: minutes === undefined ? {} : { minutes },
  });
export const setTeacher = (enabled: boolean) =>
  api.request<LearningOut>("/learning/settings", { method: "PUT", body: { enabled } });
export const listTopics = (archived: boolean, signal?: AbortSignal) =>
  api.request<TopicOut[]>(`/learning/topics${archived ? "?archived=true" : ""}`, { signal });
export const createTopic = (body: { title: string; notes?: string }) =>
  api.request<TopicOut>("/learning/topics", { method: "POST", body });
export const updateTopic = (id: string, body: { title?: string; notes?: string; status?: "active" | "archived" }) =>
  api.request<TopicOut>(`/learning/topics/${id}`, { method: "PATCH", body });
export const deleteTopic = (id: string) => api.request<void>(`/learning/topics/${id}`, { method: "DELETE" });
export const topicCards = (id: string, signal?: AbortSignal) =>
  api.request<CardOut[]>(`/learning/topics/${id}/cards`, { signal });
export const dueCards = (signal?: AbortSignal) => api.request<CardOut[]>("/learning/due", { signal });
export const reviewCard = (id: string, rating: 1 | 2 | 3 | 4) =>
  api.request<CardOut>(`/learning/cards/${id}/review`, { method: "POST", body: { rating } });
