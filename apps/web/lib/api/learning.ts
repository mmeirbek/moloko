import type { CardOut, LearningOut, TopicOut } from "@moloko/shared-types";

import { api } from "./client";

export const learningKeys = {
  all: ["learning"] as const,
  overview: ["learning", "overview"] as const,
  due: ["learning", "due"] as const,
  topics: (archived: boolean) => ["learning", "topics", archived] as const,
  cards: (topicId: string) => ["learning", "cards", topicId] as const,
};

export const getLearning = (signal?: AbortSignal) => api.request<LearningOut>("/learning", { signal });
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
