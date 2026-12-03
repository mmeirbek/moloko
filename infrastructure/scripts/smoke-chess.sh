#!/usr/bin/env bash
# Smoke check of a built chess image: no network, read-only, one position through Stockfish.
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
})().catch((e) => { console.error(e.message); process.exit(1); });
'
