// The service end to end with fake engines: Maia plays with its rating's network and one node,
// Stockfish keeps doing the rest.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const PORT = 18_000 + Math.floor(Math.random() * 2000);
const dir = mkdtempSync(join(tmpdir(), "moloko-chess-server-"));
const maiaDir = join(dir, "maia");

function fakeEngine(name: string, bestmove: string): { path: string; log: string } {
  const path = join(dir, name);
  const log = join(dir, `${name}.log`);
  writeFileSync(
    path,
    `#!/usr/bin/env node
const fs = require("node:fs");
require("node:readline").createInterface({ input: process.stdin }).on("line", (line) => {
  fs.appendFileSync(${JSON.stringify(log)}, line + "\\n");
  if (line === "uci") console.log("uciok");
  else if (line === "isready") console.log("readyok");
  else if (line.startsWith("go")) { console.log("info depth 1 multipv 1 score cp 10 pv ${bestmove}"); console.log("bestmove ${bestmove}"); }
});
`,
  );
  chmodSync(path, 0o755);
  return { path, log };
}

const stockfish = fakeEngine("stockfish", "e2e4");
const lc0 = fakeEngine("lc0", "d2d4");
let server: ReturnType<typeof spawn>;

const call = (body: unknown) =>
  fetch(`http://127.0.0.1:${PORT}/v1/play`, {
    method: "POST",
    headers: { authorization: "Bearer t", "content-type": "application/json" },
    body: JSON.stringify(body),
  });

before(async () => {
  mkdirSync(maiaDir);
  for (const r of [1100, 1900]) writeFileSync(join(maiaDir, `maia-${r}.pb.gz`), "");
  writeFileSync(join(maiaDir, "notes.txt"), "");
  server = spawn(process.execPath, [join(import.meta.dirname, "server.ts")], {
    env: {
      ...process.env,
      CHESS_PORT: String(PORT),
      CHESS_SERVICE_TOKEN: "t",
      CHESS_ENGINE_PATH: stockfish.path,
      CHESS_MAIA_PATH: lc0.path,
      CHESS_MAIA_DIR: maiaDir,
    },
    stdio: "ignore",
  });
  for (let i = 0; i < 100; i++) {
    try {
      if ((await fetch(`http://127.0.0.1:${PORT}/health`)).ok) return;
    } catch {
      // not up yet
    }
    await new Promise((r) => setTimeout(r, 50));
  }
  throw new Error("the service did not start");
});

after(() => {
  server.kill();
  rmSync(dir, { recursive: true, force: true });
});

test("health lists the installed Maia ratings", async () => {
  const health = await (await fetch(`http://127.0.0.1:${PORT}/health`)).json();
  assert.deepEqual(health.maia, [1100, 1900]);
});

test("Maia plays with its rating's network and one node; switching rating switches the network", async () => {
  const first = await call({ fen: START, maia: 1100 });
  assert.equal(first.status, 200);
  assert.deepEqual(await first.json(), {
    uci: "d2d4",
    san: "d4",
    fen_after: "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b KQkq - 0 1",
    over: null,
  });
  await call({ fen: START, maia: 1100 });
  await call({ fen: START, maia: 1900 });
  const sent = readFileSync(lc0.log, "utf8").split("\n");
  assert.deepEqual(
    sent.filter((l) => l.startsWith("setoption name WeightsFile")),
    [`setoption name WeightsFile value ${join(maiaDir, "maia-1100.pb.gz")}`, `setoption name WeightsFile value ${join(maiaDir, "maia-1900.pb.gz")}`],
  );
  assert.deepEqual(sent.filter((l) => l.startsWith("go")), ["go nodes 1", "go nodes 1", "go nodes 1"]);
  assert.ok(!sent.some((l) => l.includes("Hash") || l.includes("UCI_")), "Lc0 gets no Stockfish options");
});

test("a rating without a network is refused", async () => {
  const res = await call({ fen: START, maia: 1500 });
  assert.equal(res.status, 400);
  assert.match((await res.json()).error, /1100, 1900/);
});

test("without maia the opponent is Stockfish at the asked strength", async () => {
  const res = await call({ fen: START, nodes: 300_000, elo: 2200 });
  assert.equal((await res.json()).uci, "e2e4");
  const sent = readFileSync(stockfish.log, "utf8");
  assert.match(sent, /setoption name UCI_Elo value 2200/);
  assert.match(sent, /go nodes 300000/);
});
