// Simple tactical facts for the teacher (#127): what a move does on the board, found with
// chess.js (BSD-2-Clause) and plain ray walking — no search. The engine says whether a move is
// good; these facts say *why* in words a coach uses (fork, pin, skewer, discovered attack).
import { Chess, type Color, type PieceSymbol, type Square } from "chess.js";

import { hangingPieces, RulesError } from "./rules.ts";

const VALUE: Record<PieceSymbol, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };
const ROOK_DIRS = [[1, 0], [-1, 0], [0, 1], [0, -1]] as const;
const BISHOP_DIRS = [[1, 1], [1, -1], [-1, 1], [-1, -1]] as const;
const FILES = "abcdefgh";

export type TacticKind =
  | "check"
  | "mate"
  | "capture"
  | "promotion"
  | "castle"
  | "fork"
  | "pin"
  | "skewer"
  | "discovered_attack"
  | "hangs";

export interface Tactic {
  kind: TacticKind;
  from: string; // the square of the piece doing it
  targets: string[]; // what it hits ("Nd5" style names in `names`)
  names: string[];
}

export interface MoveFacts {
  uci: string;
  san: string;
  fen_after: string;
  over: "checkmate" | "stalemate" | "draw" | null;
  material: number; // White minus Black after the move, in pawns
  tactics: Tactic[];
}

export interface PositionFacts {
  fen: string;
  turn: Color;
  over: MoveFacts["over"];
  in_check: boolean;
  material: number;
  hanging: { w: string[]; b: string[] };
}

const nameOf = (type: PieceSymbol, square: string) => (type === "p" ? "" : type.toUpperCase()) + square;

function sq(file: number, rank: number): Square | null {
  if (file < 0 || file > 7 || rank < 0 || rank > 7) return null;
  return `${FILES[file]}${rank + 1}` as Square;
}

function coords(square: string): [number, number] {
  return [FILES.indexOf(square[0]), Number(square[1]) - 1];
}

function material(chess: Chess): number {
  let sum = 0;
  for (const row of chess.board()) {
    for (const p of row) if (p && p.type !== "k") sum += (p.color === "w" ? 1 : -1) * VALUE[p.type];
  }
  return sum;
}

function over(chess: Chess): MoveFacts["over"] {
  if (chess.isCheckmate()) return "checkmate";
  if (chess.isStalemate()) return "stalemate";
  if (chess.isDraw()) return "draw";
  return null;
}

/** Enemy pieces a piece on `square` attacks (chess.js attackers, so pins and x-rays are exact). */
function attackedBy(chess: Chess, square: Square, color: Color): Square[] {
  const enemy: Color = color === "w" ? "b" : "w";
  const out: Square[] = [];
  for (const row of chess.board()) {
    for (const p of row) {
      if (p && p.color === enemy && chess.attackers(p.square, color).includes(square)) out.push(p.square);
    }
  }
  return out;
}

function forkOf(chess: Chess, square: Square, color: Color): Tactic | null {
  const piece = chess.get(square);
  if (!piece) return null;
  const enemy: Color = color === "w" ? "b" : "w";
  const targets = attackedBy(chess, square, color).filter((t) => {
    const target = chess.get(t);
    if (!target) return false;
    return target.type === "k" || VALUE[target.type] > VALUE[piece.type] || !chess.isAttacked(t, enemy);
  });
  if (targets.length < 2) return null;
  return {
    kind: "fork",
    from: square,
    targets,
    names: targets.map((t) => nameOf(chess.get(t)!.type, t)),
  };
}

/** Pins and skewers along the rays of a long-range piece on `square`. */
function lineTactics(chess: Chess, square: Square, color: Color): Tactic[] {
  const piece = chess.get(square);
  if (!piece || !["b", "r", "q"].includes(piece.type)) return [];
  const dirs = piece.type === "b" ? BISHOP_DIRS : piece.type === "r" ? ROOK_DIRS : [...ROOK_DIRS, ...BISHOP_DIRS];
  const out: Tactic[] = [];
  const [f0, r0] = coords(square);
  for (const [df, dr] of dirs) {
    const hits: Square[] = [];
    let f = f0 + df;
    let r = r0 + dr;
    let s = sq(f, r);
    while (s && hits.length < 2) {
      const p = chess.get(s);
      if (p) {
        if (p.color === color) break;
        hits.push(s);
      }
      f += df;
      r += dr;
      s = sq(f, r);
    }
    if (hits.length < 2) continue;
    const [front, back] = hits.map((h) => chess.get(h)!);
    let kind: TacticKind | null = null;
    if (front.type === "k" || VALUE[front.type] > VALUE[back.type]) kind = back.type === "p" ? null : "skewer";
    else if (back.type === "k" || VALUE[back.type] > VALUE[front.type]) kind = "pin";
    if (!kind) continue;
    out.push({ kind, from: square, targets: hits, names: hits.map((h) => nameOf(chess.get(h)!.type, h)) });
  }
  return out;
}

function lineKeys(tactics: Tactic[]): Set<string> {
  return new Set(tactics.map((t) => `${t.kind}:${t.from}:${t.targets.join(",")}`));
}

/** Facts of one legal move from `fen` (UCI). Throws RulesError when it is not legal there. */
export function moveFacts(fen: string, uci: string): MoveFacts {
  let chess: Chess;
  try {
    chess = new Chess(fen);
  } catch (error) {
    throw new RulesError(`invalid FEN: ${(error as Error).message.slice(0, 200)}`);
  }
  const color = chess.turn();
  const enemy: Color = color === "w" ? "b" : "w";
  const before = new Chess(chess.fen());
  // Lines of every long-range piece before the move: only new pins/skewers count.
  const sliders = (c: Chess) =>
    c.board().flat().filter((p) => p && p.color === color && ["b", "r", "q"].includes(p.type)).map((p) => p!.square);
  const linesBefore = lineKeys(sliders(before).flatMap((s) => lineTactics(before, s, color)));
  const attacksBefore = new Map(sliders(before).map((s) => [s, new Set(attackedBy(before, s, color))]));
  let move;
  try {
    move = chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  } catch {
    throw new RulesError(`illegal move ${uci.slice(0, 5)} in this position`);
  }
  const tactics: Tactic[] = [];
  const to = move.to as Square;
  const checkers = chess.inCheck() ? chess.attackers(chess.findPiece({ type: "k", color: enemy })[0], color) : [];
  if (chess.isCheckmate()) tactics.push({ kind: "mate", from: to, targets: [], names: [] });
  else if (chess.inCheck()) tactics.push({ kind: "check", from: checkers[0] ?? to, targets: [], names: [] });
  if (move.isCapture()) tactics.push({ kind: "capture", from: move.from, targets: [to], names: [nameOf(move.captured!, to)] });
  if (move.isPromotion()) tactics.push({ kind: "promotion", from: move.from, targets: [to], names: [] });
  const castle = move.isKingsideCastle() || move.isQueensideCastle();
  if (castle) tactics.push({ kind: "castle", from: move.from, targets: [to], names: [] });
  const fork = forkOf(chess, to, color);
  if (fork) tactics.push(fork);
  for (const t of sliders(chess).flatMap((s) => lineTactics(chess, s, color))) {
    if (!linesBefore.has(`${t.kind}:${t.from}:${t.targets.join(",")}`)) tactics.push(t);
  }
  for (const s of castle ? [] : sliders(chess)) {
    if (s === to) continue;
    const old = attacksBefore.get(s) ?? new Set<Square>();
    const fresh = attackedBy(chess, s, color).filter((t) => !old.has(t) && VALUE[chess.get(t)!.type] >= 3);
    if (fresh.length) {
      tactics.push({ kind: "discovered_attack", from: s, targets: fresh, names: fresh.map((t) => nameOf(chess.get(t)!.type, t)) });
    }
  }
  const hung = hangingPieces(chess, color);
  if (hung.length) {
    tactics.push({ kind: "hangs", from: to, targets: hung.map((h) => h.replace(/^[A-Z]/, "")), names: hung });
  }
  return {
    uci: move.from + move.to + (move.promotion ?? ""),
    san: move.san,
    fen_after: chess.fen(),
    over: over(chess),
    material: material(chess),
    tactics,
  };
}

/** Facts of a position: whose move, check, material and the pieces left en prise on both sides. */
export function positionFacts(fen: string): PositionFacts {
  let chess: Chess;
  try {
    chess = new Chess(fen);
  } catch (error) {
    throw new RulesError(`invalid FEN: ${(error as Error).message.slice(0, 200)}`);
  }
  return {
    fen: chess.fen(),
    turn: chess.turn(),
    over: over(chess),
    in_check: chess.inCheck(),
    material: material(chess),
    hanging: { w: hangingPieces(chess, "w"), b: hangingPieces(chess, "b") },
  };
}
