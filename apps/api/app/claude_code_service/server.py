"""The `claude-code` service: Anthropic's official Claude Code CLI, signed in with the owner's
Claude subscription (Pro/Max), run for agents' tasks (issue #63). Only the backend and the worker
reach it (their own network, a shared token).

The owner signs in once inside the container with Anthropic's own flow:
``docker compose exec claude-code claude auth login`` (or puts a ``claude setup-token`` token in
.env as CLAUDE_CODE_OAUTH_TOKEN). The credential never leaves this container: moloko's backend
only asks whether the sign-in works. Anthropic does not allow apps to collect or relay Claude
sign-in tokens, so nothing here accepts or returns one.

The container is the sandbox (no docker socket, no database, only its own home; an agent's task
runs in a copy of it that the sandbox runner starts with only that task's folder,
app/sandbox/cli_runs.py), so Claude Code runs with ``bypassPermissions`` (owner, 2026-11-04:
agents have full access). Nothing may bill the API: API-key variables are removed from its
environment, a repository's own .claude settings are not loaded, and a run that reports any
API-key source is stopped. One agent's task at a time, like Codex. Standard library only — this
file is copied into the image as it is (infrastructure/docker/claude-code.Dockerfile).

API (all but /v1/health need ``Authorization: Bearer $CLAUDE_CODE_SERVICE_TOKEN``):
  GET  /v1/health  → {"ok": true}
  GET  /v1/status  → {"logged_in": bool, "method": str|null, "expires_at": str|null,
                      "version": str, "last_check": {...}|null}
  POST /v1/check   → {"ok": bool, "error": str|null, ...status}   (one tiny model call)
  POST /v1/logout  → status after ``claude auth logout``
  POST /v1/run     {"cwd": "<dir under the workspaces>", "prompt": "...", "model": "..."|null,
                    "session_id": "..."|null, "wait_seconds": N|null,
                    "partial": bool, "fast": bool, "own_tools": bool (default true),
                    "images": [{"media_type": "image/jpeg", "data": "<base64>"}]|null,
                    "mcp": {"url": "http://backend:8000/...", "key": "mcc_..."}|null,
                    "git": {"url": "http://backend:8000/api/v1/git", "key": "mgt_...",
                            "name": "<GitHub login>"|null}|null}
                   (409 if busy longer; at most 32 MB)
                   → JSON Lines: Claude Code's own events (``--output-format stream-json``),
                     then {"type": "moloko.exit", "code": N, "stderr": "<last lines>"}
  POST /v1/warm    {"cwd": "...", "model": "..."}  → {"ok": true}: have a fast run ready

Pictures go to the model as image blocks of the prompt's user message: with images the prompt
is sent with ``--input-format stream-json`` (one user message: the text, then "Picture N:" and
each image), never written to disk. ``client_composed`` keeps the text as written (no ``@file``
expansion, no slash commands).

``mcp``: moloko's own tools for this run (a chat answer's GitHub reads), the run's only MCP
server (``--mcp-config`` + ``--strict-mcp-config``), reached over HTTP with a short-lived key;
a fast run takes none (no tools).

``git`` (an agent's task): ``git`` in the CLI's shell reaches GitHub through moloko's git proxy.
GitHub URLs (https, ssh) are rewritten to ``url`` and the task's key goes along as a header for
that URL only (``GIT_CONFIG_*``): the GitHub token never comes here — no ``GH_TOKEN``, no
credential helper, nothing in a file; commits carry the owner's GitHub login.

``partial``: the answer's text streams as it is written (chat). ``fast`` (voice mode): one short
answer without tools or session, low effort, from a process started ahead of time — Claude Code
takes about a second to start, which a spoken answer cannot wait. Its prompt is always one
stream-json user message, so pictures work there too. Fast runs have their own one-at-a-time
line: without tools they touch nothing an agent's task uses, and a spoken answer must not wait
behind a task that runs for an hour. Other ``partial`` runs (provider calls: chat answers,
plans, summaries) have a line of their own too, for the same reason: a chat answer must not
wait behind an agent's task. They keep no session on disk (``--no-session-persistence``): a
transcript of every chat answer in the CLI's home would be a second copy of the owner's
chats and memory that forgetting and deleting a chat never reach. ``own_tools: false``: a
plain model reply (an Orchestrator's plan, a summary) — the CLI gets no tools of its own
(``--tools ""``).
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import fcntl
import hmac
import json
import os
import re
import select
import signal
import socket
import subprocess
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
WORKSPACES = Path(os.environ.get("CLAUDE_CODE_WORKSPACES", "/data/workspaces")).resolve()
TOKEN = os.environ.get("CLAUDE_CODE_SERVICE_TOKEN", "")
TIMEOUT = int(os.environ.get("CLAUDE_CODE_RUN_TIMEOUT_SECONDS", "3600"))
QUEUE_WAIT = int(os.environ.get("CLAUDE_CODE_QUEUE_WAIT_SECONDS", "1800"))
# How long a process started ahead for a fast run waits for its prompt before it is ended.
SPARE_SECONDS = int(os.environ.get("CLAUDE_CODE_SPARE_SECONDS", "600"))
CHECK_MODEL = os.environ.get("CLAUDE_CODE_CHECK_MODEL", "haiku")
HOME = Path(os.environ.get("HOME", "/claude-home"))
STATE_FILE = HOME / "moloko-state.json"
MAX_BODY = 32_000_000  # a prompt with its pictures (base64)
IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")
MAX_IMAGES = 100  # Anthropic's limit for one request
STDERR_KEEP = 2000

# Anything that could make Claude Code use (and bill) an API key or another provider, and the
# service's own token: never in the CLI's environment.
_STRIPPED_ENV = (
    "CLAUDE_CODE_SERVICE_TOKEN",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_BEDROCK_BASE_URL",
    "ANTHROPIC_VERTEX_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "AWS_BEARER_TOKEN_BEDROCK",
    "GH_TOKEN",
    "GITHUB_TOKEN",
)

# The folder of the backend's chat calls (app/providers/claude_code_provider.py CHAT_FOLDER),
# made at start: in the service the workspaces are a folder of the home volume.
CHAT_FOLDER = ".claude-code-chat"
# A per-task container (started by the sandbox runner) ends itself when no run has been in
# progress for this long; 0 = never (the long-lived service).
IDLE_EXIT = int(os.environ.get("CLAUDE_CODE_IDLE_EXIT_SECONDS", "0"))


class SignInLine:
    """One agent's task at a time on the sign-in, across the per-task containers that share
    the home volume: an flock on a file there, dropped by the kernel when its holder ends."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._here = threading.Lock()
        self._fd: int | None = None

    def acquire(self, timeout: float = -1) -> bool:
        deadline = time.monotonic() + timeout if timeout >= 0 else None
        if not self._here.acquire(timeout=timeout):
            return False
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            self._here.release()
            raise
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if deadline is not None and time.monotonic() >= deadline:
                    os.close(fd)
                    self._here.release()
                    return False
                time.sleep(0.2)
                continue
            self._fd = fd
            return True

    def release(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)
        self._here.release()

    def __enter__(self) -> SignInLine:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


class Idle:
    """How long no run has been in progress (for IDLE_EXIT)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._busy = 0
        self._since = time.monotonic()

    @contextlib.contextmanager
    def running(self) -> Any:
        with self._lock:
            self._busy += 1
        try:
            yield
        finally:
            with self._lock:
                self._busy -= 1
                self._since = time.monotonic()

    def for_seconds(self) -> float:
        with self._lock:
            return 0.0 if self._busy else time.monotonic() - self._since


class SignInCopy:
    """The sign-in in a task's own container (app/sandbox/cli_runs.py): its home is an empty
    tmpfs, so the CLI reads and refreshes a copy there, and only the service's sign-in file is
    mounted (at ``shared``). A refresh spends the old refresh token, so it must reach the
    service's file: whichever side changed since the last look is copied to the other, this
    side first. Never a half-written file (it must parse)."""

    def __init__(self, shared: Path, local: Path) -> None:
        self.shared, self.local = shared, local
        self.seen: bytes | None = None

    def sync(self) -> None:
        for source, target in ((self.local, self.shared), (self.shared, self.local)):
            data = self._read(source)
            if data is not None and data != self.seen:
                self._put(target, data)
                self.seen = data
                return

    def keep(self, every: float = 1.0) -> None:
        while True:
            with contextlib.suppress(OSError):
                self.sync()
            time.sleep(every)

    @staticmethod
    def _read(path: Path) -> bytes | None:
        try:
            data = path.read_bytes()
            json.loads(data)
        except (FileNotFoundError, ValueError):
            return None
        return data

    @staticmethod
    def _put(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # in place: the service's file is a single-file mount, it cannot be replaced
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(data)


_one_at_a_time = SignInLine(HOME / "moloko-run.lock")  # agents' tasks
IDLE = Idle()
# In a task's own container: the service's sign-in file, and the task's sessions folder.
SIGN_IN = SignInCopy(Path("/sign-in/.credentials.json"), HOME / ".claude" / ".credentials.json")
SESSIONS = Path("/sessions")
_one_reply_at_a_time = threading.Lock()  # provider calls: chat answers, plans, summaries
_one_fast_at_a_time = threading.Lock()  # spoken answers
_state_lock = threading.Lock()
# Never echo anything that looks like a credential back (stderr goes to the backend's logs).
_SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]+|Bearer\s+\S+"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|m[cg][ct]_[A-Za-z0-9._-]{16,})"
)


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


def inside_workspaces(cwd: str) -> Path | None:
    """The run's folder: an existing directory under the workspaces volume, else None."""
    path = (WORKSPACES / cwd).resolve()
    if path != WORKSPACES and WORKSPACES not in path.parents:
        return None
    return path if path.is_dir() else None


def base_command(model: str | None) -> list[str]:
    cmd = [
        CLAUDE,
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        # the container is the sandbox; the owner gave agents full access (2026-11-04)
        "--permission-mode",
        "bypassPermissions",
        # only this container's own settings: a cloned repository's .claude/settings*.json
        # could switch the CLI to an API key (apiKeyHelper, env) or add hooks
        "--setting-sources",
        "user",
    ]
    if model:
        cmd += ["--model", model]
    return cmd


def mcp_config(mcp: dict[str, str]) -> str:
    """moloko's tools as the only MCP server of a run: HTTP, with the run's own short-lived
    key (it opens moloko's GitHub reads for one chat answer, nothing else; the GitHub token
    itself stays in the backend)."""
    server = {
        "type": "http",
        "url": mcp["url"],
        "headers": {"Authorization": f"Bearer {mcp['key']}"},
    }
    return json.dumps({"mcpServers": {"moloko": server}})


def parse_mcp(raw: Any) -> dict[str, str] | None:
    """The request's MCP server, checked: an http(s) URL and a plain key. ValueError otherwise."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("mcp must be an object")
    url, key = raw.get("url"), raw.get("key")
    if not isinstance(url, str) or not re.fullmatch(r"https?://[A-Za-z0-9._:/-]{1,300}", url):
        raise ValueError("mcp.url must be an http(s) URL")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._-]{16,300}", key):
        raise ValueError("mcp.key is not a key")
    return {"url": url, "key": key}


def parse_git(raw: Any) -> dict[str, str] | None:
    """The request's git proxy, checked: an http(s) URL, a plain key, a GitHub login or none.
    ValueError otherwise."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("git must be an object")
    url, key, name = raw.get("url"), raw.get("key"), raw.get("name")
    if not isinstance(url, str) or not re.fullmatch(r"https?://[A-Za-z0-9._:/-]{1,300}", url):
        raise ValueError("git.url must be an http(s) URL")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._-]{16,300}", key):
        raise ValueError("git.key is not a key")
    if name is not None and (
        not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", name)
    ):
        raise ValueError("git.name is not a GitHub login")
    return {"url": url.rstrip("/"), "key": key, "name": name or ""}


def git_env(git: dict[str, str]) -> dict[str, str]:
    """git's settings for one run, as environment variables: GitHub through the proxy."""
    base = git["url"]
    config = [
        (f"url.{base}/github.com/.insteadOf", "https://github.com/"),
        (f"url.{base}/github.com/.insteadOf", "git@github.com:"),
        (f"url.{base}/github.com/.insteadOf", "ssh://git@github.com/"),
        (f"http.{base}/.extraHeader", f"Authorization: Bearer {git['key']}"),
    ]
    if git["name"]:
        config += [
            ("user.name", git["name"]),
            ("user.email", f"{git['name']}@users.noreply.github.com"),
        ]
    env = {"GIT_CONFIG_COUNT": str(len(config)), "GIT_TERMINAL_PROMPT": "0"}
    for i, (key, value) in enumerate(config):
        env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"] = key, value
    return env


CHAT_DENIED = ("Bash(gh *)", "Bash(git *)", "Bash(ssh *)")


def run_command(
    model: str | None,
    session_id: str | None,
    partial: bool = False,
    messages: bool = False,
    mcp: dict[str, str] | None = None,
    own_tools: bool = True,
) -> list[str]:
    cmd = base_command(model)
    if not own_tools:
        cmd += ["--tools", ""]
    if mcp is not None:  # only moloko's server: none from the home folder or a repository
        cmd += ["--mcp-config", mcp_config(mcp), "--strict-mcp-config"]
    if partial:  # a provider call (a chat answer, a plan), not an agent's task
        # The chat's shell has no GitHub sign-in on purpose; probing it made the model tell
        # the owner «нет доступа» while GitHub was connected. moloko's tools are the way.
        cmd += ["--disallowedTools", *CHAT_DENIED, "--include-partial-messages"]
        if not session_id:
            cmd += ["--no-session-persistence"]
    if messages:  # the prompt with pictures: one user message as JSON (user_message)
        cmd += ["--input-format", "stream-json"]
    if session_id:
        cmd += ["--resume", session_id]
    return cmd  # the prompt comes on stdin


def fast_command(model: str | None) -> list[str]:
    """A spoken answer: no tools, no session, low effort (no thinking before the first word),
    streamed as written. The prompt comes later as one stream-json message, so the process can
    start before it is known."""
    return [
        *base_command(model),
        "--tools",
        "",
        "--no-session-persistence",
        "--effort",
        "low",
        "--include-partial-messages",
        "--input-format",
        "stream-json",
    ]


def _start(cmd: list[str], cwd: Path, git: dict[str, str] | None = None) -> subprocess.Popen[str]:
    return subprocess.Popen(  # noqa: S603 — fixed program, arguments built above
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=run_env(git),
        cwd=str(cwd),
        start_new_session=True,  # so a stop ends Claude Code and everything it started
    )


class Spares:
    """One Claude Code process per (folder, model), started ahead for the next fast run and
    ended after SPARE_SECONDS unused. Taking one starts the next; nothing is started until a
    fast run or a warm-up asks, so an owner who never uses voice mode never has one."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ready: dict[
            tuple[Path, str | None], tuple[subprocess.Popen[str], threading.Timer]
        ] = {}

    def warm(self, cwd: Path, model: str | None) -> None:
        with self._lock:
            key = (cwd, model)
            held = self._ready.get(key)
            if held is not None and held[0].poll() is None:
                return
            proc = _start(fast_command(model), cwd)
            timer = threading.Timer(SPARE_SECONDS, self._expire, args=(key, proc))
            timer.daemon = True
            timer.start()
            self._ready[key] = (proc, timer)

    def take(self, cwd: Path, model: str | None) -> subprocess.Popen[str]:
        """A started process for this run (a fresh one if none is ready); the next is started."""
        with self._lock:
            held = self._ready.pop((cwd, model), None)
        if held is not None:
            held[1].cancel()
        proc = (
            held[0]
            if held is not None and held[0].poll() is None
            else _start(fast_command(model), cwd)
        )
        self.warm(cwd, model)
        return proc

    def _expire(self, key: tuple[Path, str | None], proc: subprocess.Popen[str]) -> None:
        with self._lock:
            if self._ready.get(key, (None,))[0] is proc:
                del self._ready[key]
        _kill(proc)

    def clear(self) -> None:
        with self._lock:
            held, self._ready = list(self._ready.values()), {}
        for proc, timer in held:
            timer.cancel()
            _kill(proc)


SPARES = Spares()


def parse_images(raw: Any) -> list[dict[str, str]]:
    """The request's pictures, checked: known types, real base64. ValueError otherwise."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_IMAGES:
        raise ValueError("images must be a list")
    images = []
    for item in raw:
        if not isinstance(item, dict) or item.get("media_type") not in IMAGE_TYPES:
            raise ValueError("unknown picture type")
        data = item.get("data")
        if not isinstance(data, str) or not data:
            raise ValueError("picture without data")
        try:
            base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("picture data is not base64") from None
        images.append({"media_type": str(item["media_type"]), "data": data})
    return images


def user_message(prompt: str, images: list[dict[str, str]]) -> str:
    """The prompt and its pictures as one stream-json user message (a line of stdin)."""
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for n, image in enumerate(images, start=1):
        content.append({"type": "text", "text": f"Picture {n}:"})
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image["media_type"],
                    "data": image["data"],
                },
            }
        )
    message = {
        "type": "user",
        "message": {"role": "user", "content": content},
        "parent_tool_use_id": None,
        "client_composed": True,  # the text as written: no @file expansion, no /commands
    }
    return json.dumps(message) + "\n"


def run_env(git: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _STRIPPED_ENV}
    if git is not None:
        env.update(git_env(git))
    if not env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)  # empty in .env = sign in with auth login
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"  # no telemetry or error reports
    env["DISABLE_AUTOUPDATER"] = "1"  # the image is read-only and pinned
    return env


def bills_an_api_key(event: dict[str, Any]) -> bool:
    """Claude Code's first event names where its credential came from: anything but the
    subscription sign-in ("none" = no API key) would bill the API."""
    if event.get("type") != "system" or event.get("subtype") != "init":
        return False
    return str(event.get("apiKeySource") or "none") != "none"


def auth_failed(event: dict[str, Any]) -> bool:
    if event.get("type") != "result" or not event.get("is_error"):
        return False
    status = event.get("api_error_status")
    text = str(event.get("result") or "").lower()
    return status in (401, 403) or "authenticat" in text or "/login" in text


def _claude(*args: str, timeout: int) -> subprocess.CompletedProcess[str]:
    """One short Claude Code command with fixed arguments (no input from requests)."""
    return subprocess.run(  # noqa: S603 — fixed program and arguments
        [CLAUDE, *args], capture_output=True, text=True, timeout=timeout, check=False, env=run_env()
    )


def _read_state() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def remember_check(ok: bool, error: str | None) -> None:
    """The last check (or a run that hit a sign-in error): «expired» survives a page reload."""
    with _state_lock:
        state = _read_state()
        state["last_check"] = {"ok": ok, "error": error, "at": int(time.time())}
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(STATE_FILE)


def login_status() -> dict[str, Any]:
    out: dict[str, Any] = {
        "logged_in": False,
        "method": None,
        "expires_at": None,
        "version": "",
        "last_check": _read_state().get("last_check"),
    }
    try:
        done = _claude("auth", "status", "--json", timeout=30)
        out["version"] = _claude("--version", timeout=30).stdout.strip()
        data = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return out
    if isinstance(data, dict):
        out["logged_in"] = bool(data.get("loggedIn"))
        out["method"] = str(data["authMethod"]) if data.get("authMethod") else None
        out["expires_at"] = str(data["loginExpiresAt"]) if data.get("loginExpiresAt") else None
    return out


def check_signin() -> dict[str, Any]:
    """One tiny real call: is the sign-in accepted by Anthropic right now?"""
    cmd = [*base_command(CHECK_MODEL), "--tools", "", "--no-session-persistence"]
    try:
        done = subprocess.run(  # noqa: S603 — fixed program, arguments built above
            cmd,
            input="Reply with the single word OK.",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            env=run_env(),
            cwd=str(WORKSPACES) if WORKSPACES.is_dir() else None,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": redact(str(exc))[:300]}
    ok, error = False, ""
    for line in done.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if bills_an_api_key(event):
            return {"ok": False, "error": "Claude Code is set up with an API key, not the plan"}
        if event.get("type") == "result":
            ok = not event.get("is_error")
            error = "" if ok else str(event.get("result") or "")
    if not ok and not error:
        error = done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "no answer"
    return {"ok": ok, "error": redact(error)[:300] or None}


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

    def do_POST(self) -> None:
        if self.path not in ("/v1/run", "/v1/warm", "/v1/check", "/v1/logout"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if not self._authorized():
            return
        if self.path == "/v1/check":
            result = check_signin()
            remember_check(result["ok"], result["error"])
            self._json(HTTPStatus.OK, {**login_status(), **result})
            return
        if self.path == "/v1/logout":
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                _claude("auth", "logout", timeout=30)
            with _state_lock:
                STATE_FILE.unlink(missing_ok=True)
            SPARES.clear()  # started with the old sign-in
            self._json(HTTPStatus.OK, login_status())
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "body required (at most 32 MB)"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            prompt = str(body["prompt"]) if self.path == "/v1/run" else ""
            cwd = inside_workspaces(str(body["cwd"]))
        except (KeyError, ValueError, TypeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "need cwd and prompt"})
            return
        try:
            images = parse_images(body.get("images"))
            mcp = parse_mcp(body.get("mcp"))
            git = parse_git(body.get("git"))
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        if cwd is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "cwd must be a folder of the workspaces"})
            return
        model = str(body["model"]) if body.get("model") else None
        if self.path == "/v1/warm":
            SPARES.warm(cwd, model)
            self._json(HTTPStatus.OK, {"ok": True})
            return
        fast = body.get("fast") is True
        try:
            wait = min(int(body.get("wait_seconds") or QUEUE_WAIT), QUEUE_WAIT)
        except (TypeError, ValueError):
            wait = QUEUE_WAIT
        partial = body.get("partial") is True
        line = _one_fast_at_a_time if fast else _one_reply_at_a_time if partial else _one_at_a_time
        with IDLE.running():
            if not line.acquire(timeout=wait):
                self._json(HTTPStatus.CONFLICT, {"error": "busy"})
                return
            try:
                if fast:
                    self._run(SPARES.take(cwd, model), user_message(prompt, images))
                else:
                    session = str(body["session_id"]) if body.get("session_id") else None
                    own_tools = body.get("own_tools") is not False
                    cmd = run_command(
                        model,
                        session,
                        partial=partial,
                        messages=bool(images),
                        mcp=mcp,
                        own_tools=own_tools,
                    )
                    text = user_message(prompt, images) if images else prompt
                    self._run(_start(cmd, cwd, git), text)
            finally:
                line.release()

    def _run(self, proc: subprocess.Popen[str], prompt: str) -> None:
        stderr: list[str] = []
        reader = threading.Thread(target=lambda: stderr.extend(proc.stderr or []), daemon=True)
        reader.start()
        timer = threading.Timer(TIMEOUT, lambda: _kill(proc))
        timer.start()
        # A stop closes the connection: end Claude Code at once, even in a long silent step.
        threading.Thread(target=_kill_on_hangup, args=(self.connection, proc), daemon=True).start()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(prompt)
            proc.stdin.close()
            for line in proc.stdout:
                if not line.strip():
                    continue
                event = _parse(line)
                if event is not None and bills_an_api_key(event):
                    _kill(proc)
                    refused = {
                        "type": "moloko.refused",
                        "message": "Claude Code would use an API key instead of the plan",
                    }
                    self._chunk(json.dumps(refused) + "\n")
                    break
                if event is not None and auth_failed(event):
                    remember_check(False, redact(str(event.get("result") or ""))[:300])
                self._chunk(line if line.endswith("\n") else line + "\n")
            code = proc.wait()
            reader.join(timeout=5)
            tail = redact("".join(stderr))[-STDERR_KEEP:]
            self._chunk(json.dumps({"type": "moloko.exit", "code": code, "stderr": tail}) + "\n")
            self._chunk("")
        except (BrokenPipeError, ConnectionResetError):
            _kill(proc)  # the backend stopped the task (or went away)
        finally:
            timer.cancel()
            if proc.poll() is None:
                _kill(proc)

    def _chunk(self, text: str) -> None:
        data = text.encode()
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()


def _parse(line: str) -> dict[str, Any] | None:
    try:
        event = json.loads(line)
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def _kill_on_hangup(conn: socket.socket, proc: subprocess.Popen[str]) -> None:
    while proc.poll() is None:
        try:
            readable, _, _ = select.select([conn], [], [], 1.0)
            if readable and not conn.recv(1, socket.MSG_PEEK):
                _kill(proc)
                return
        except (OSError, ValueError):
            _kill(proc)
            return


def _kill(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)


def main() -> None:
    # Without a token it still starts (healthy), but refuses every request but /v1/health.
    with contextlib.suppress(OSError):  # read-only in a per-task container: no chat there
        (WORKSPACES / CHAT_FOLDER).mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):  # the task containers mount it (cli_runs.py)
        _one_at_a_time.path.touch()
    if IDLE_EXIT > 0:  # a task's own container: transcripts in the task's sessions folder
        with contextlib.suppress(OSError):
            (HOME / ".claude").mkdir(exist_ok=True)
            (HOME / ".claude" / "projects").symlink_to(SESSIONS, target_is_directory=True)
        if SIGN_IN.shared.exists():  # not with CLAUDE_CODE_OAUTH_TOKEN
            SIGN_IN.sync()
            threading.Thread(target=SIGN_IN.keep, daemon=True).start()
    port = int(os.environ.get("CLAUDE_CODE_SERVICE_PORT", "8096"))
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # noqa: S104 — own network
    if IDLE_EXIT > 0:
        threading.Thread(target=end_when_idle, args=(httpd, IDLE_EXIT), daemon=True).start()
    httpd.serve_forever()


def end_when_idle(httpd: ThreadingHTTPServer, seconds: float) -> None:
    """A per-task container ends itself when unused, even if the worker that started it is
    gone (Docker then removes it)."""
    while IDLE.for_seconds() < seconds:
        time.sleep(1)
    httpd.shutdown()


if __name__ == "__main__":
    main()
