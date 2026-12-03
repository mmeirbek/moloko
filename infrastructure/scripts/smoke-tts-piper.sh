#!/usr/bin/env bash
# Smoke check of a built tts-piper image: no network, read-only, no capabilities; it must get
# healthy and read a Russian and an English sentence aloud (MP3 and WAV).
#   infrastructure/scripts/smoke-tts-piper.sh moloko-tts-piper:ci
set -euo pipefail
IMAGE="${1:?usage: smoke-tts-piper.sh <image>}"
NAME="tts-piper-smoke-$$"
docker run -d --rm --name "$NAME" --network none --read-only --tmpfs /tmp:size=64m \
  --cap-drop ALL --security-opt no-new-privileges "$IMAGE" >/dev/null
cleanup() {
  local status=$?
  if [[ $status -ne 0 ]]; then docker logs "$NAME" 2>&1 | tail -30 || true; fi
  docker rm -f "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker exec "$NAME" python -c '
import json, time, urllib.error, urllib.request
base = "http://127.0.0.1:8890"
for _ in range(240):
    try:
        if urllib.request.urlopen(base + "/health", timeout=2).status == 200:
            break
    except (urllib.error.URLError, OSError):
        pass
    time.sleep(0.5)
else:
    raise SystemExit("not healthy in 120 s")
def speak(text, fmt, voice=""):
    body = json.dumps({"model": "piper", "input": text, "voice": voice, "response_format": fmt})
    req = urllib.request.Request(base + "/v1/audio/speech", body.encode(), {"content-type": "application/json"})
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=60) as resp:
        data, langs = resp.read(), resp.headers["X-Languages"]
    return data, langs, time.monotonic() - started
mp3, langs, took = speak("Привет! Я прочитаю ответ вслух. Then some English.", "mp3", "coral")
assert langs == "ru,en", langs
assert len(mp3) > 5000 and (mp3[:3] == b"ID3" or mp3[0] == 0xFF), len(mp3)
wav, langs, _ = speak("Hello.", "wav", "onyx")
assert wav[:4] == b"RIFF" and langs == "en", langs
print(f"tts-piper smoke ok: {len(mp3)} bytes of mp3 in {took:.2f}s")
'
