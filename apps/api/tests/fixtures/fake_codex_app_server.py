"""A stand-in for `codex app-server` (JSON-RPC over stdio) for tests of the Codex service.

Every message it gets is appended to $FAKE_LOG as one JSON line. What a turn does is set by
its prompt: "ok" works and finishes, "fail" fails, "hang" says one thing and then waits for an
interrupt, "steer" waits for the owner's note and repeats it.
"""

import json
import os
import sys
from typing import Any


def send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def note(method: str, params: dict[str, Any]) -> None:
    send({"method": method, "params": params})


def message(thread: str, text: str) -> None:
    item = {"type": "agentMessage", "id": "m", "text": text}
    note("item/completed", {"threadId": thread, "turnId": "tu-1", "item": item})


def finish(thread: str, status: str = "completed", error: dict[str, Any] | None = None) -> None:
    turn: dict[str, Any] = {"id": "tu-1", "status": status, "error": error, "items": []}
    note("turn/completed", {"threadId": thread, "turn": turn})


def main() -> None:
    log = open(os.environ["FAKE_LOG"], "a")  # noqa: SIM115 — open for the process's life
    threads = 0
    waiting = ""  # what the turn in progress waits for
    thread = ""
    for line in sys.stdin:
        msg = json.loads(line)
        log.write(json.dumps(msg) + "\n")
        log.flush()
        method, params, rid = msg.get("method"), msg.get("params") or {}, msg.get("id")
        if method is None or method == "initialized":  # an answer, a notification
            continue
        if method == "initialize":
            send({"id": rid, "result": {"userAgent": "fake"}})
        elif method in ("thread/start", "thread/resume"):
            threads += 1
            thread = params.get("threadId") or f"th-{threads}"
            send({"id": rid, "result": {"thread": {"id": thread}}})
        elif method == "turn/start":
            send({"id": rid, "result": {"turn": {"id": "tu-1", "status": "inProgress"}}})
            prompt = params["input"][0]["text"]
            note("turn/started", {"threadId": thread, "turn": {"id": "tu-1"}})
            if prompt == "ok":
                # Codex asks for an approval: the service declines it.
                send({"id": "srv-1", "method": "item/commandExecution/requestApproval"})
                cmd = {
                    "type": "commandExecution",
                    "id": "c",
                    "command": "pytest -q",
                    "aggregatedOutput": "3 passed",
                    "exitCode": 0,
                }
                note("item/completed", {"threadId": thread, "turnId": "tu-1", "item": cmd})
                note("item/completed", {"threadId": "other", "item": {"type": "agentMessage"}})
                message(thread, "done")
                usage = {
                    "total": {"inputTokens": 150, "outputTokens": 40, "cachedInputTokens": 20},
                    "last": {"inputTokens": 50, "outputTokens": 10, "cachedInputTokens": 20},
                }
                note("thread/tokenUsage/updated", {"threadId": thread, "tokenUsage": usage})
                finish(thread)
            elif prompt == "fail":
                finish(thread, "failed", {"message": "unexpected status 401 Unauthorized"})
            elif prompt == "hang":
                message(thread, "working")
                waiting = "interrupt"
            elif prompt == "steer":
                waiting = "steer"
        elif method == "turn/steer":
            send({"id": rid, "result": {"turnId": "tu-1"}})
            if waiting == "steer":
                message(thread, "heard: " + params["input"][0]["text"])
                finish(thread)
                waiting = ""
        elif method == "turn/interrupt":
            send({"id": rid, "result": {}})
            if waiting == "interrupt":
                finish(thread, "interrupted")
                waiting = ""
        elif rid is not None:
            send({"id": rid, "error": {"code": -32601, "message": f"unknown {method}"}})


if __name__ == "__main__":
    main()
