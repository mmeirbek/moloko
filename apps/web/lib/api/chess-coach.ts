import type {
  CoachAskIn,
  CoachGameOut,
  CoachHintOut,
  CoachOverviewOut,
  CoachPrefsIn,
  CoachPrefsOut,
  LessonProgressOut,
  MistakeGroupOut,
  OpeningOut,
} from "@moloko/shared-types";

import { api } from "./client";
import { readSse } from "./sse";

export const coachKeys = {
  overview: ["chess", "coach"] as const,
  mistakes: ["chess", "coach", "mistakes"] as const,
  openings: ["chess", "coach", "openings"] as const,
  progress: ["chess", "coach", "progress"] as const,
};

export const getCoach = (signal?: AbortSignal) => api.request<CoachOverviewOut>("/chess/coach", { signal });
export const setCoachPrefs = (body: CoachPrefsIn) =>
  api.request<CoachPrefsOut>("/chess/coach/prefs", { method: "PUT", body });
export const startCoachGame = (level: number, color: "white" | "black") =>
  api.request<CoachGameOut>("/chess/coach/play", { method: "POST", body: { level, color } });
export const playCoachMove = (gameId: string, uci: string, ply: number) =>
  api.request<CoachGameOut>(`/chess/coach/play/${gameId}/move`, { method: "POST", body: { uci, ply } });
export const coachHint = (gameId: string) =>
  api.request<CoachHintOut>(`/chess/coach/play/${gameId}/hint`, { method: "POST" });
export const coachTakeback = (gameId: string) =>
  api.request<CoachGameOut>(`/chess/coach/play/${gameId}/takeback`, { method: "POST" });
export const coachResign = (gameId: string) =>
  api.request<CoachGameOut>(`/chess/coach/play/${gameId}/resign`, { method: "POST" });
export const getMistakeGroups = (signal?: AbortSignal) =>
  api.request<MistakeGroupOut[]>("/chess/coach/mistakes", { signal });
export const getMyOpenings = (signal?: AbortSignal) => api.request<OpeningOut[]>("/chess/coach/openings", { signal });
export const getLessonProgress = (signal?: AbortSignal) =>
  api.request<LessonProgressOut[]>("/chess/coach/lessons/progress", { signal });
export const setLessonProgress = (lessonId: string, step: number, completed: boolean) =>
  api.request<LessonProgressOut>(`/chess/coach/lessons/${lessonId}/progress`, {
    method: "PUT",
    body: { step, completed },
  });

/** An arrow the teacher draws: from engine lines or board facts, never from the model. */
export interface CoachArrowEvent {
  from: string;
  to: string;
  kind: "good" | "bad" | "threat" | "idea";
}

export interface CoachFacts {
  arrows?: CoachArrowEvent[];
  fen?: string;
  ply?: number;
  over?: string | null;
  class?: string;
  best_san?: string;
  lines?: { san: string; uci: string; win: number; line: string }[];
}

export interface CoachDone {
  kind: "model" | "model_cut" | "template";
  removed: number;
  model: string | null;
  text: string;
  incomplete?: boolean;
}

export interface CoachStreamHandlers {
  onFacts?: (facts: CoachFacts) => void;
  onSentence?: (text: string) => void;
  onDone?: (done: CoachDone) => void;
  onError?: (message: string) => void;
}

async function consume(response: Response, handlers: CoachStreamHandlers): Promise<void> {
  if (!response.body) return;
  for await (const { event, data } of readSse(response.body)) {
    const d = data as Record<string, unknown>;
    if (event === "facts") handlers.onFacts?.(d as CoachFacts);
    else if (event === "delta") handlers.onSentence?.(String(d.text ?? ""));
    else if (event === "done") handlers.onDone?.(d as unknown as CoachDone);
    else if (event === "error") handlers.onError?.(String(d.message ?? ""));
  }
}

/** The teacher's words on the owner's move, sentence by sentence (each checked by the backend). */
export async function streamMoveComment(
  gameId: string,
  ply: number,
  why: boolean,
  handlers: CoachStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await api.stream(`/chess/coach/play/${gameId}/comment`, {
    method: "POST",
    body: { ply, why },
    signal,
  });
  await consume(response, handlers);
}

/** "What to do here?" about a FEN or a PGN. */
export async function streamAsk(body: CoachAskIn, handlers: CoachStreamHandlers, signal?: AbortSignal): Promise<void> {
  const response = await api.stream("/chess/coach/ask", { method: "POST", body, signal });
  await consume(response, handlers);
}
