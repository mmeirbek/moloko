import assert from "node:assert/strict";
import { test } from "node:test";

import { parsePgn, position, RulesError, sanLine } from "./rules.ts";
import { parseInfo } from "./uci.ts";

const SCHOLAR = `[Event "Casual"]
[White "a"]
[Black "b"]
[Result "1-0"]

1. e4 { [%clk 0:05:00] } 1... e5 { [%clk 0:04:58] } 2. Qh5 { a comment } 2... Nc6 3. Bc4 Nf6 4. Qxf7# 1-0`;

test("a PGN becomes plies with FENs, UCI, clocks and facts", () => {
  const game = parsePgn(SCHOLAR);
  assert.equal(game.headers.White, "a");
  assert.equal(game.plies.length, 7);
  assert.equal(game.over, "checkmate");
  const [e4, e5, qh5] = game.plies;
  assert.equal(e4.uci, "e2e4");
  assert.equal(e4.clock_ms, 300_000);
  assert.equal(e5.clock_ms, 298_000);
  assert.equal(e5.color, "b");
  // After 2. Qh5 the queen is attacked by nothing; the e5 pawn is attacked and defended by nothing.
  assert.equal(qh5.san, "Qh5");
  assert.deepEqual(game.plies[1].hanging, []);
  assert.ok(game.plies[2].hanging.length === 0);
  assert.equal(game.plies[6].check, true);
  assert.equal(game.plies[6].material, 1);
  assert.ok(!JSON.stringify(game).includes("a comment"), "comments are never returned");
});

test("a piece left en prise is reported", () => {
  // 1. e4 d5 2. Nf3?? (the e4 pawn is attacked by d5 and undefended)
  const game = parsePgn("1. e4 d5 2. Nf3 *");
  assert.deepEqual(game.plies[2].hanging, ["e4"]);
});

test("illegal PGN and FEN are refused", () => {
  assert.throws(() => parsePgn("1. e4 e5 2. Ke3 Ke6 3. Qxh8 *"), RulesError);
  assert.throws(() => position("not a fen"), RulesError);
});

test("UCI lines become SAN until the first illegal move", () => {
  const start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  assert.deepEqual(sanLine(start, ["e2e4", "e7e5", "g1f3", "a1a8"]), ["e4", "e5", "Nf3"]);
});

test("engine info lines are parsed; bounds and strings are skipped", () => {
  const info = parseInfo("info depth 18 seldepth 25 multipv 2 score cp -35 nodes 100 pv e7e5 g1f3");
  assert.deepEqual(info, { multipv: 2, depth: 18, cp: -35, mate: null, pv: ["e7e5", "g1f3"] });
  assert.equal(parseInfo("info depth 18 score cp 20 lowerbound nodes 5 pv e2e4")?.cp, undefined);
  assert.equal(parseInfo("info string NNUE evaluation enabled"), null);
  assert.equal(parseInfo("info depth 5 score mate -3 pv a2a3")?.mate, -3);
});
