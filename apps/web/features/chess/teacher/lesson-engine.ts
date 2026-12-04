// Lessons on the board (#127): a lesson is a start position and steps. The board for a step is
// found by replaying the steps before it with chess.js (BSD-2), so a lesson can never show an
// illegal position; lessons.test.ts replays every built-in lesson.
import { Chess } from "chess.js";

import type { ArrowKind, BoardArrow } from "./interactive-board";

export type ArrowSpec = [from: string, to: string, kind?: ArrowKind];

interface StepBase {
  /** Jump to this position before the step (lessons from several of the owner's games). */
  fen?: string;
  orientation?: "white" | "black";
  arrows?: ArrowSpec[];
  marks?: string[];
}

export type LessonStep =
  | (StepBase & { kind: "say"; text: string })
  | (StepBase & { kind: "play"; san: string; text: string })
  | (StepBase & {
      kind: "task";
      text: string;
      /** Moves that solve it; the first is the one the lesson continues with. */
      accept: string[];
      hint: string;
      success: string;
      /** Arrows shown after a wrong try or "show me" (defaults to the first accepted move). */
      answerArrows?: ArrowSpec[];
    });

export type LessonCategory = "mine" | "tactics" | "endgame" | "opening";

export interface Lesson {
  id: string;
  category: LessonCategory;
  /** Built-in lessons take their title and summary from the messages (ru + en) by id. */
  title?: string;
  summary?: string;
  fen: string;
  orientation: "white" | "black";
  steps: LessonStep[];
}

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export interface BoardState {
  fen: string;
  orientation: "white" | "black";
  lastMove: { from: string; to: string } | null;
}

function move(state: BoardState, san: string): BoardState {
  const chess = new Chess(state.fen);
  const m = chess.move(san); // throws on an illegal move: the lesson test catches it
  return { ...state, fen: chess.fen(), lastMove: { from: m.from, to: m.to } };
}

function enter(state: BoardState, step: LessonStep): BoardState {
  let next = state;
  if (step.fen) next = { ...next, fen: new Chess(step.fen).fen(), lastMove: null };
  if (step.orientation) next = { ...next, orientation: step.orientation };
  return next;
}

function after(state: BoardState, step: LessonStep): BoardState {
  const entered = enter(state, step);
  if (step.kind === "play") return move(entered, step.san);
  if (step.kind === "task") return move(entered, step.accept[0] ?? "");
  return entered;
}

/** The board while step `index` is shown: a `play` step shows its move made, a `task` waits
 *  for the owner (``solved`` = its answer is on the board). */
export function boardAt(lesson: Lesson, index: number, solved = false): BoardState {
  let state: BoardState = { fen: lesson.fen, orientation: lesson.orientation, lastMove: null };
  for (const step of lesson.steps.slice(0, index)) state = after(state, step);
  const step = lesson.steps[index];
  if (!step) return state;
  if (step.kind === "play" || (step.kind === "task" && solved)) return after(state, step);
  return enter(state, step);
}

export function arrowsOf(specs: ArrowSpec[] | undefined): BoardArrow[] {
  return (specs ?? []).map(([from, to, kind]) => ({ from, to, kind: kind ?? "idea" }));
}

const clean = (san: string) => san.replace(/[+#!?]+$/, "");

/** Does the owner's move solve the task? The SAN is chess.js's, so "Nc7" equals "Nc7+". */
export function solves(step: Extract<LessonStep, { kind: "task" }>, san: string): boolean {
  return step.accept.some((a) => clean(a) === clean(san));
}

/** The arrow of the expected answer (for "show me"). */
export function answerArrows(fen: string, step: Extract<LessonStep, { kind: "task" }>): BoardArrow[] {
  if (step.answerArrows) return arrowsOf(step.answerArrows);
  try {
    const m = new Chess(fen).move(step.accept[0] ?? "");
    return [{ from: m.from, to: m.to, kind: "good" }];
  } catch {
    return [];
  }
}
