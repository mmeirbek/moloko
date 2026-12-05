#!/usr/bin/env bash
# Smoke check of a built chess image: no network, read-only, one position through Stockfish
# and one move of Maia (Lc0) for every installed rating.
#   infrastructure/scripts/smoke-chess.sh moloko-chess:ci
set -euo pipefail
IMAGE="${1:?usage: smoke-chess.sh <image>}"
NAME="moloko-chess-smoke-$$"
docker run -d --rm --name "$NAME" --network none --read-only --tmpfs /tmp \
  -e CHESS_SERVICE_TOKEN=smoke -e CHESS_ENGINE_THREADS=1 -e CHESS_ENGINE_HASH_MB=16 "$IMAGE" >/dev/null
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT
docker exec "$NAME" node -e '
const headers = { authorization: "Bearer smoke", "content-type": "application/json" };
const call = (path, body) => fetch("http://127.0.0.1:8097" + path, { method: "POST", headers, body: JSON.stringify(body) });
(async () => {
  for (let i = 0; i < 50; i++) {
    try { if ((await fetch("http://127.0.0.1:8097/health")).ok) break; } catch {}
    await new Promise((r) => setTimeout(r, 200));
  }
  const unauth = await fetch("http://127.0.0.1:8097/v1/eval", { method: "POST", body: "{}" });
  if (unauth.status !== 401) throw new Error("no token was accepted");
  const res = await call("/v1/eval", { fens: ["6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"], nodes: 50000 });
  const data = await res.json();
  const line = data.positions?.[0]?.lines?.[0];
  if (res.status !== 200 || line?.san !== "Rd8#") throw new Error("unexpected answer: " + JSON.stringify(data));
  console.log("chess smoke ok:", line.san, "mate", line.mate);
  const { maia } = await (await fetch("http://127.0.0.1:8097/health")).json();
  if (!Array.isArray(maia) || maia.length === 0) throw new Error("no Maia networks installed");
  for (const rating of maia) {
    const played = await call("/v1/play", { fen: "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", maia: rating });
    const move = await played.json();
    if (played.status !== 200 || !move.san) throw new Error("Maia " + rating + ": " + JSON.stringify(move));
    console.log("maia", rating, "after 1. e4:", move.san);
  }
})().catch((e) => { console.error(e.message); process.exit(1); });
'
