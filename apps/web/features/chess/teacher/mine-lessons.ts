// Lessons built from the owner's own games (#127): positions where the engine found a mistake
// (find the better move, then see the engine's line) and the openings the owner plays. Every
// move comes from the engine's stored lines or the owner's games and is replayed by chess.js;
// what is not legal is left out.
import type { MistakeGroupOut, MistakePositionOut, OpeningOut } from "@moloko/shared-types";
import { Chess } from "chess.js";

import { START_FEN, type Lesson, type LessonStep } from "./lesson-engine";

const NEAR_BEST = 5; // Win% points: a move this close to the best one also solves the task

function legal(fen: string, san: string): string | null {
  try {
    return new Chess(fen).move(san).san;
  } catch {
    return null;
  }
}

/** The moves that solve a mistake position: the best and those within 5 % of it. */
export function acceptedMoves(position: MistakePositionOut): string[] {
  const best = position.lines[0]?.win ?? null;
  const candidates = [
    position.best_san,
    ...position.lines.filter((l) => best === null || (l.win ?? 0) >= best - NEAR_BEST).map((l) => l.san),
  ];
  const out: string[] = [];
  for (const san of candidates) {
    const ok = san ? legal(position.fen, san) : null;
    if (ok && !out.includes(ok) && ok !== legal(position.fen, position.played_san)) out.push(ok);
  }
  return out;
}

export interface MineTexts {
  title: (group: MistakeGroupOut) => string;
  summary: (group: MistakeGroupOut) => string;
  intro: (group: MistakeGroupOut) => string;
  task: (p: MistakePositionOut) => string;
  hint: (p: MistakePositionOut, from: string) => string;
  success: (p: MistakePositionOut) => string;
  line: (p: MistakePositionOut) => string;
}

function positionSteps(p: MistakePositionOut, texts: MineTexts): LessonStep[] {
  const accept = acceptedMoves(p);
  if (accept.length === 0) return [];
  const chess = new Chess(p.fen);
  const best = chess.move(accept[0] ?? "");
  const orientation = p.fen.split(" ")[1] === "w" ? "white" : "black";
  const steps: LessonStep[] = [
    {
      kind: "task",
      fen: p.fen,
      orientation,
      text: texts.task(p),
      accept,
      hint: texts.hint(p, best.from),
      success: texts.success(p),
    },
  ];
  // The rest of the engine's line after the best move (at most three more plies).
  const first = p.lines[0];
  const pv = first && first.san === accept[0] ? first.pv_san.slice(1, 4) : [];
  for (const [i, san] of pv.entries()) {
    let ok: string;
    try {
      ok = chess.move(san).san;
    } catch {
      break; // the rest would start from a wrong position
    }
    steps.push({ kind: "play", san: ok, text: i === 0 ? texts.line(p) : ok });
  }
  return steps;
}

export function mistakeLessons(groups: MistakeGroupOut[], texts: MineTexts): Lesson[] {
  return groups
    .map((group): Lesson | null => {
      const steps = group.positions.flatMap((p) => positionSteps(p, texts));
      if (steps.length === 0) return null;
      const first = group.positions.find((p) => acceptedMoves(p).length > 0);
      return {
        id: `mine-${group.key}`.toLowerCase().replace(/[^a-z0-9_:-]/g, "-").slice(0, 64),
        category: "mine",
        title: texts.title(group),
        summary: texts.summary(group),
        fen: first?.fen ?? START_FEN,
        orientation: first?.fen.split(" ")[1] === "b" ? "black" : "white",
        steps: [{ kind: "say", text: texts.intro(group) }, ...steps],
      };
    })
    .filter((l): l is Lesson => l !== null);
}

export interface OpeningTexts {
  title: (o: OpeningOut) => string;
  summary: (o: OpeningOut) => string;
  end: (o: OpeningOut) => string;
}

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "x";
}

export function openingLessons(openings: OpeningOut[], texts: OpeningTexts): Lesson[] {
  return openings
    .map((o): Lesson | null => {
      const chess = new Chess();
      const steps: LessonStep[] = [];
      for (const san of o.moves) {
        try {
          const m = chess.move(san);
          const n = Math.ceil(chess.history().length / 2);
          steps.push({ kind: "play", san: m.san, text: m.color === "w" ? `${n}. ${m.san}` : `${n}...${m.san}` });
        } catch {
          break;
        }
      }
      if (steps.length === 0) return null;
      steps.push({ kind: "say", text: texts.end(o) });
      return {
        id: `mine-opening-${o.my_color}-${slug(o.name)}`.slice(0, 64),
        category: "mine",
        title: texts.title(o),
        summary: texts.summary(o),
        fen: START_FEN,
        orientation: o.my_color,
        steps,
      };
    })
    .filter((l): l is Lesson => l !== null);
}
