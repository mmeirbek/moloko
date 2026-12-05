#!/usr/bin/env bash
# Smoke check of the local embedding service exactly as compose runs it: the pinned
# text-embeddings-inference image with infrastructure/embed/serve.sh, no network, read-only,
# no capabilities, uid 10001, the model from a volume. It must get ready, embed Russian text
# into 1024 numbers and put a Russian question nearer the matching sentence than the others.
# Prints the time for one sentence and the memory used.
#   infrastructure/scripts/smoke-embed.sh [model-volume]   (default: moloko_embed-models)
# The volume must hold the downloaded model (`docker compose up embed-models`, ~2.3 GB);
# that is why CI does not run this.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VOLUME="${1:-moloko_embed-models}"
IMAGE="$(awk '/^  embed:/{f=1} f && /image:/{print $2; exit}' "$ROOT/docker-compose.yml")"
NAME="embed-smoke-$$"
docker volume inspect "$VOLUME" >/dev/null || { echo "no volume $VOLUME" >&2; exit 1; }
docker run -d --rm --name "$NAME" --network none --read-only --tmpfs /tmp:size=64m \
  --cap-drop ALL --security-opt no-new-privileges --user 10001:10001 \
  --cpus "${EMBED_CPUS:-4}" --memory "${EMBED_MEMORY:-4g}" \
  -e RAYON_NUM_THREADS="${EMBED_CPUS:-4}" -e HF_HUB_OFFLINE=1 \
  -v "$VOLUME:/models:ro" -v "$ROOT/infrastructure/embed:/opt/embed:ro" \
  --entrypoint bash "$IMAGE" /opt/embed/serve.sh >/dev/null
cleanup() {
  local status=$?
  if [[ $status -ne 0 ]]; then docker logs "$NAME" 2>&1 | tail -30 || true; fi
  docker rm -f "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

started=$SECONDS
until docker exec "$NAME" curl -fsS -o /dev/null http://127.0.0.1:8300/health 2>/dev/null; do
  (( SECONDS - started > 240 )) && { echo "not ready in 240 s" >&2; exit 1; }
  sleep 1
done
echo "ready in $((SECONDS - started)) s"

embed() {
  docker exec "$NAME" curl -fsS -H 'content-type: application/json' \
    -d "$1" -w '\n%{time_total}' http://127.0.0.1:8300/v1/embeddings
}
embed '{"input":["Разогрев."]}' >/dev/null
one="$(embed '{"input":["Сколько стоит молоко на ферме?"]}')"
many="$(embed '{"input":["Цена молока на ферме — 90 рублей за литр.","Помидоры нужно поливать каждый день.","Встреча перенесена на пятницу."]}')"
python3 -I -c '
import json, math, sys
one, many = sys.argv[1].rsplit("\n", 1), sys.argv[2].rsplit("\n", 1)
q = json.loads(one[0])["data"][0]["embedding"]
docs = [d["embedding"] for d in sorted(json.loads(many[0])["data"], key=lambda d: d["index"])]
assert len(q) == 1024, len(q)
cos = lambda a, b: sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
scores = [round(cos(q, d), 3) for d in docs]
assert scores[0] > max(scores[1:]), scores
print(f"one Russian sentence: {float(one[1]):.3f} s; similarity {scores}")
' "$one" "$many"
docker stats --no-stream --format 'memory: {{.MemUsage}}' "$NAME"
echo "embed smoke ok"
