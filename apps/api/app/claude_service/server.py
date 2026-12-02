"""The `claude-code` service: Anthropic's official, unmodified Claude Code CLI, signed in with the
owner's own Claude subscription (owner's decision 2026-12-02), run for agents' tasks. Only the
backend and the worker reach it (their own network, a shared token). The owner signs in once
inside the container — ``docker compose exec -it claude-code claude auth login`` — and the
sign-in stays in this container's home volume: moloko never sees, stores or forwards it
(Anthropic: developers may not collect or intermediate Claude.ai credentials).

The container is the sandbox (no docker socket, no database, only the agents' workspaces and its
own home), so Claude Code runs with ``--permission-mode bypassPermissions`` as a non-root user,
as Anthropic's docs require for that mode. One run at a time: the subscription is one person's.
Standard library only — this file is copied into the image as it is.

API (all but /v1/health need ``Authorization: Bearer $CLAUDE_CODE_SERVICE_TOKEN``):
  GET  /v1/health  → {"ok": true}
  GET  /v1/status  → {"logged_in": bool, "mode": "subscription"|"api_key"|null, "version": str,
                      "expires_at": "<ISO time the sign-in ends>"|null}
  PUT  /v1/github  {"token": "..."|null, "login": "..."|null} — the owner's GitHub access
  POST /v1/run     {"cwd": "<dir under the workspaces>", "prompt": "...", "model": "..."|null,
                    "session_id": "..."|null, "wait_seconds": N|null}  (409 if busy longer)
                   → JSON Lines: Claude Code's own events (``claude -p --output-format
                     stream-json``), then {"type": "moloko.exit", "code": N, "stderr": "..."}
"""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import re
import signal
import subprocess
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
WORKSPACES = Path(os.environ.get("CLAUDE_CODE_WORKSPACES", "/data/workspaces")).resolve()
TOKEN = os.environ.get("CLAUDE_CODE_SERVICE_TOKEN", "")
TIMEOUT = int(os.environ.get("CLAUDE_CODE_RUN_TIMEOUT_SECONDS", "3600"))
QUEUE_WAIT = int(os.environ.get("CLAUDE_CODE_QUEUE_WAIT_SECONDS", "1800"))
MAX_BODY = 2_000_000
STDERR_KEEP = 2000

_one_at_a_time = threading.Lock()
_SECRET = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]+"
    r"|Bearer\s+\S+|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
)
GITHUB_FILE = Path(os.environ.get("HOME", "/claude-home")) / "moloko-github.json"
# Never passed to Claude Code: an API key would take precedence over the subscription sign-in,
# and the service token is ours.
_DROP_ENV = ("CLAUDE_CODE_SERVICE_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


def inside_workspaces(cwd: str) -> Path | None:
    path = (WORKSPACES / cwd).resolve()
    if path != WORKSPACES and WORKSPACES not in path.parents:
        return None
    return path if path.is_dir() else None


def run_command(model: str | None, session_id: str | None) -> list[str]:
    cmd = [
        CLAUDE,
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        # the container is the sandbox (Anthropic: use this mode only in a container or VM)
        "--permission-mode",
        "bypassPermissions",
    ]
    if model:
        cmd += ["--model", model]
    if session_id:
        cmd += ["--resume", session_id]
    return cmd  # the prompt comes on stdin


def _claude(*args: str, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — fixed program and arguments
        [CLAUDE, *args], capture_output=True, text=True, timeout=timeout, check=False, env=_env()
    )


def login_status() -> dict[str, Any]:
    try:
        done = _claude("auth", "status", timeout=30)
        version = _claude("--version", timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return {"logged_in": False, "mode": None, "version": ""}
    try:  # `claude auth status` prints JSON: loggedIn, authMethod, loginExpiresAt
        data = json.loads(done.stdout)
    except ValueError:
        data = {}
    if isinstance(data, dict) and "loggedIn" in data:
        logged_in = bool(data.get("loggedIn"))
        method = str(data.get("authMethod") or "").lower()
        expires = data.get("loginExpiresAt")
    else:  # an older CLI: plain text
        said = (done.stdout + done.stderr).lower()
        logged_in = done.returncode == 0 and "not logged in" not in said
        method, expires = ("api_key" if "api key" in said else ""), None
    mode = ("api_key" if "api" in method else "subscription") if logged_in else None
    return {
        "logged_in": logged_in,
        "mode": mode,
        "version": version,
        "expires_at": str(expires) if logged_in and expires else None,
    }


def save_github(token: str | None, login: str | None) -> bool:
    if not token:
        GITHUB_FILE.unlink(missing_ok=True)
        return False
    GITHUB_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = GITHUB_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"token": token, "login": login or ""}, fh)
    tmp.replace(GITHUB_FILE)
    return True


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _DROP_ENV}
    try:
        saved = json.loads(GITHUB_FILE.read_text())
    except (OSError, ValueError):
        return env
    token, login = str(saved.get("token") or ""), str(saved.get("login") or "")
    if not token:
        return env
    helper = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
    config = [("credential.https://github.com.helper", helper)]
    if login:
        config += [("user.name", login), ("user.email", f"{login}@users.noreply.github.com")]
    env.update({"GH_TOKEN": token, "GITHUB_TOKEN": token, "GIT_CONFIG_COUNT": str(len(config))})
    for i, (key, value) in enumerate(config):
        env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"] = key, value
    return env


class Handler(BaseHTTPRequestHandler):
    server_version = "moloko-claude-code"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        return  # no request logs: bodies are the owner's prompts

    def _json(self, status: int, body: Any) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if TOKEN and hmac.compare_digest(given.encode(), TOKEN.encode()):
            return True
        self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
        return False

    def do_GET(self) -> None:
        if self.path == "/v1/health":
            self._json(HTTPStatus.OK, {"ok": True})
        elif not self._authorized():
            return
        elif self.path == "/v1/status":
            self._json(HTTPStatus.OK, login_status())
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_PUT(self) -> None:
        if self.path != "/v1/github":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if not self._authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length)) if 0 < length <= 10_000 else {}
            saved = save_github(body.get("token"), body.get("login"))
        except (ValueError, OSError, AttributeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "need token (or null)"})
            return
        self._json(HTTPStatus.OK, {"ok": True, "github": saved})

    def do_POST(self) -> None:
        if self.path != "/v1/run":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if not self._authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "body required (at most 2 MB)"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            prompt = str(body["prompt"])
            cwd = inside_workspaces(str(body["cwd"]))
        except (KeyError, ValueError, TypeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "need cwd and prompt"})
            return
        if cwd is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "cwd must be a folder of the workspaces"})
            return
        try:
            wait = min(int(body.get("wait_seconds") or QUEUE_WAIT), QUEUE_WAIT)
        except (TypeError, ValueError):
            wait = QUEUE_WAIT
        if not _one_at_a_time.acquire(timeout=wait):
            self._json(HTTPStatus.CONFLICT, {"error": "busy"})
            return
        try:
            model, session = body.get("model"), body.get("session_id")
            self._run(prompt, str(model) if model else None, str(session) if session else None, cwd)
        finally:
            _one_at_a_time.release()

    def _run(self, prompt: str, model: str | None, session_id: str | None, cwd: Path) -> None:
        proc = subprocess.Popen(  # noqa: S603 — fixed program, arguments built above
            run_command(model, session_id),
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=_env(),
            start_new_session=True,  # a stop ends Claude Code and everything it started
        )
        stderr: list[str] = []
        reader = threading.Thread(target=lambda: stderr.extend(proc.stderr or []), daemon=True)
        reader.start()
        timer = threading.Timer(TIMEOUT, lambda: _kill(proc))
        timer.start()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(prompt)
            proc.stdin.close()
            for line in proc.stdout:
                if line.strip():
                    self._chunk(line if line.endswith("\n") else line + "\n")
            code = proc.wait()
            reader.join(timeout=5)
            tail = redact("".join(stderr))[-STDERR_KEEP:]
            self._chunk(json.dumps({"type": "moloko.exit", "code": code, "stderr": tail}) + "\n")
            self._chunk("")
        except (BrokenPipeError, ConnectionResetError):
            _kill(proc)
        finally:
            timer.cancel()
            if proc.poll() is None:
                _kill(proc)

    def _chunk(self, text: str) -> None:
        data = text.encode()
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()


def _kill(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)


def main() -> None:
    port = int(os.environ.get("CLAUDE_CODE_SERVICE_PORT", "8096"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()  # noqa: S104 — own network


if __name__ == "__main__":
    main()
