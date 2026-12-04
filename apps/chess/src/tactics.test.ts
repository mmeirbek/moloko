import assert from "node:assert/strict";
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { RulesError } from "./rules.ts";
import { moveFacts, positionFacts } from "./tactics.ts";
import { Engine } from "./uci.ts";

const kinds = (fen: string, uci: string) => moveFacts(fen, uci).tactics.map((t) => t.kind);

test("a knight fork of king and rook", () => {
  const facts = moveFacts("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7");
  assert.equal(facts.san, "Nc7+");
  const fork = facts.tactics.find((t) => t.kind === "fork");
  assert.ok(fork);
  assert.deepEqual([...fork.targets].sort(), ["a8", "e8"]);
  assert.ok(kinds("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7").includes("check"));
});

test("a pin to the king and a skewer through it", () => {
  const pin = moveFacts("4k3/7p/2n5/8/3P4/8/8/3BK3 w - - 0 1", "d1a4").tactics.find((t) => t.kind === "pin");
  assert.deepEqual(pin?.targets, ["c6", "e8"]);
  const skewer = moveFacts("q3k3/8/8/8/8/8/8/4K2R w - - 0 1", "h1h8").tactics.find((t) => t.kind === "skewer");
  assert.deepEqual(skewer?.targets, ["e8", "a8"]);
});

test("a discovered check that also attacks the queen", () => {
  const facts = moveFacts("4k3/3q4/8/8/4N3/8/8/4R1K1 w - - 0 1", "e4c5");
  const found = facts.tactics.map((t) => t.kind);
  assert.ok(found.includes("discovered_attack"));
  assert.ok(found.includes("check"));
  assert.equal(facts.tactics.find((t) => t.kind === "discovered_attack")?.from, "e1");
});

test("a piece left en prise and mate are reported", () => {
  // 1.e4 e5 2.Qh5 Nc6 3.Bc4 Nf6?? 4.Qxf7#
  const mate = moveFacts("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", "h5f7");
  assert.equal(mate.over, "checkmate");
  assert.ok(mate.tactics.some((t) => t.kind === "mate"));
  assert.ok(mate.tactics.some((t) => t.kind === "capture"));
  // 1.e4 e5 2.? d6: the c8 bishop now sees g4, so Qg4?? hangs the queen.
  const hung = moveFacts("rnbqkbnr/ppp2ppp/3p4/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3", "d1g4");
  assert.deepEqual(hung.tactics.find((t) => t.kind === "hangs")?.names, ["Qg4"]);
});

test("illegal moves and bad FENs are rules errors", () => {
  assert.throws(() => moveFacts("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "e1e3"), RulesError);
  assert.throws(() => positionFacts("not a fen"), RulesError);
  const facts = positionFacts("rnbqkbnr/ppp2ppp/3p4/4p3/4P1Q1/8/PPPP1PPP/RNB1KBNR b KQkq - 1 3");
  assert.deepEqual(facts.hanging.w, ["Qg4"]);
  assert.equal(facts.turn, "b");
});

test("a weaker engine for play is reset to full strength for analysis", async () => {
  const dir = mkdtempSync(join(tmpdir(), "moloko-chess-fake-"));
  const log = join(dir, "commands.log");
  const fake = join(dir, "fake-engine");
  writeFileSync(
    fake,
    `#!/usr/bin/env node
const fs = require("node:fs");
require("node:readline").createInterface({ input: process.stdin }).on("line", (line) => {
  fs.appendFileSync(${JSON.stringify(log)}, line + "\\n");
  if (line === "uci") console.log("uciok");
  else if (line === "isready") console.log("readyok");
  else if (line.startsWith("go")) { console.log("info depth 1 multipv 1 score cp 20 pv e2e4"); console.log("bestmove e2e4"); }
});
`,
  );
  chmodSync(fake, 0o755);
  const engine = new Engine({ path: fake, threads: 1, hashMb: 16 });
  const start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  try {
    const deadline = Date.now() + 10_000;
    await engine.search(start, 1, { nodes: 1000 }, deadline, { elo: 1500 });
    await engine.search(start, 1, { nodes: 1000 }, deadline, { elo: 1500 });
    await engine.search(start, 1, { nodes: 1000 }, deadline);
    const sent = readFileSync(log, "utf8").split("\n").filter((l) => l.startsWith("setoption name UCI"));
    assert.deepEqual(sent, [
      "setoption name UCI_LimitStrength value true",
      "setoption name UCI_Elo value 1500",
      "setoption name UCI_LimitStrength value false",
    ]);
  } finally {
    engine.kill();
    rmSync(dir, { recursive: true, force: true });
  }
});
