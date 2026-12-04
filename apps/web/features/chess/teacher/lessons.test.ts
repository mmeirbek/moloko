import type { MistakeGroupOut } from "@moloko/shared-types";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { boardAt, solves, type Lesson } from "./lesson-engine";
import { LESSONS } from "./lessons";
import { acceptedMoves, mistakeLessons, openingLessons } from "./mine-lessons";

const SQUARE = /^[a-h][1-8]$/;

function replayAll(lesson: Lesson) {
  lesson.steps.forEach((step, i) => {
    const board = boardAt(lesson, i);
    expect(() => new Chess(board.fen), `${lesson.id} step ${i}`).not.toThrow();
    for (const [from, to] of step.arrows ?? []) {
      expect(SQUARE.test(from) && SQUARE.test(to), `${lesson.id} step ${i} arrow`).toBe(true);
    }
    for (const square of step.marks ?? []) expect(SQUARE.test(square)).toBe(true);
    if (step.kind === "task") {
      // Every accepted answer is legal where the task is shown.
      for (const san of step.accept) {
        expect(() => new Chess(board.fen).move(san), `${lesson.id} step ${i}: ${san}`).not.toThrow();
      }
      boardAt(lesson, i, true);
    }
  });
  boardAt(lesson, lesson.steps.length);
}

describe("built-in lessons", () => {
  it("replay legally from start to end", () => {
    expect(LESSONS.length).toBeGreaterThanOrEqual(10);
    for (const lesson of LESSONS) replayAll(lesson);
  });

  it("have unique ids the backend accepts", () => {
    const ids = LESSONS.map((l) => l.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const id of ids) expect(id).toMatch(/^[a-z0-9][a-z0-9_:-]{0,63}$/);
  });

  it("show a play step with its move made and a task before it", () => {
    const fork = LESSONS.find((l) => l.id === "tactics-fork")!;
    const task = 2;
    expect(boardAt(fork, task).fen).toBe("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1");
    expect(boardAt(fork, task, true).lastMove).toEqual({ from: "d5", to: "c7" });
    const step = fork.steps[task]!;
    expect(step.kind === "task" && solves(step, "Nc7")).toBe(true);
    expect(step.kind === "task" && solves(step, "Nb6")).toBe(false);
  });
});

const GROUP: MistakeGroupOut = {
  key: "hung_piece",
  count: 3,
  positions: [
    {
      id: "00000000-0000-0000-0000-000000000001",
      game_id: "00000000-0000-0000-0000-000000000002",
      fen: "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1",
      ply: 41,
      played_san: "Ke2",
      best_san: "Nc7+",
      severity: "mistake",
      phase: "endgame",
      tags: ["hung_piece"],
      win_before: 90,
      win_after: 60,
      lines: [
        { san: "Nc7+", pv_san: ["Nc7+", "Kd7", "Nxa8", "Bogus"], win: 95 },
        { san: "Nb6", pv_san: ["Nb6"], win: 91.5 },
        { san: "Ke2", pv_san: ["Ke2"], win: 60 },
      ],
      opponent: "rival",
      played_at: "2026-12-01T10:00:00Z",
    },
  ],
};

const TEXTS = {
  title: () => "t",
  summary: () => "s",
  intro: () => "i",
  task: () => "find",
  hint: (_: unknown, from: string) => `look at ${from}`,
  success: () => "yes",
  line: () => "line",
};

describe("lessons from the owner's games", () => {
  it("accept the best move and those within 5 %, never the played one", () => {
    expect(acceptedMoves(GROUP.positions[0]!)).toEqual(["Nc7+", "Nb6"]);
  });

  it("continue with the engine's line only while it is legal", () => {
    const lesson = mistakeLessons([GROUP], TEXTS)[0]!;
    expect(lesson.id).toBe("mine-hung_piece");
    expect(lesson.steps.map((s) => s.kind)).toEqual(["say", "task", "play", "play"]);
    replayAll(lesson);
  });

  it("replay the owner's openings and stop at a broken move", () => {
    const lesson = openingLessons(
      [{ name: "Italian Game", my_color: "white", games: 7, score: 64, moves: ["e4", "e5", "Nf3", "Qxz9", "Nc6"] }],
      { title: () => "t", summary: () => "s", end: () => "end" },
    )[0]!;
    expect(lesson.id).toBe("mine-opening-white-italian-game");
    expect(lesson.steps.map((s) => (s.kind === "play" ? s.san : s.kind))).toEqual(["e4", "e5", "Nf3", "say"]);
    replayAll(lesson);
  });
});
