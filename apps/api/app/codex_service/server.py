"""The `codex` service: OpenAI's official Codex CLI, signed in with the owner's ChatGPT account
(owner's decision 2026-11-04: Codex with the ChatGPT sign-in), run for agents'
tasks. Only the backend and the worker reach it (their own network, a shared token); the owner
signs in once inside the container: ``docker compose exec codex codex login --device-auth``.

The container is the sandbox (no docker socket, no database, only its own home with
``auth.json``), so an agent's task runs with Codex's own sandbox off. An agent's task runs in a
copy of this container that the sandbox runner starts for it (app/sandbox/cli_runs.py): the
same file, with only that task's folder under CODEX_WORKSPACES; the long-lived service keeps
the chat calls, in a folder of its home. One run at a time across all of them (SignInLine):
OpenAI says one ``auth.json`` must not serve concurrent jobs. Standard library only —
this file is copied into the image as it is (infrastructure/docker/codex.Dockerfile).

No GitHub credential ever comes here (no ``GH_TOKEN``, no credential helper, nothing in a
file). ``git`` (an agent's task): GitHub URLs are rewritten to moloko's git proxy and the
task's short-lived key goes along as a header for that URL only, through Codex's
``shell_environment_policy.set`` (the same settings the claude-code service gives Claude Code,
docs/decisions.md «Private repositories for Claude Code tasks»). ``mcp``: moloko's tools for
this run (GitHub reads; a task's pull requests and new repositories), one HTTP MCP server with
that key. ``own_tools: false``: a plain model reply (an Orchestrator's plan, a summary) — no
shell, no web search, a read-only sandbox.

API (all but /v1/health need ``Authorization: Bearer $CODEX_SERVICE_TOKEN``):
  GET  /v1/health  → {"ok": true}
  GET  /v1/status  → {"logged_in": bool, "mode": "chatgpt"|"api_key"|null, "version": str}
  GET  /v1/models  → [{"id": "...", "name": "..."}]   (the signed-in account's models)
  POST /v1/run     {"cwd": "<dir under the workspaces>", "prompt": "...", "model": "..."|null,
                    "thread_id": "..."|null, "wait_seconds": N|null,
                    "own_tools": bool (default true),
                    "images": [{"media_type": "image/jpeg", "data": "<base64>"}]|null,
                    "mcp": {"url": "http://backend:8000/...", "key": "mcc_..."}|null,
                    "git": {"url": "http://backend:8000/api/v1/git", "key": "mgt_...",
                            "name": "<GitHub login>"|null}|null}
                   (409 if busy longer; at most 32 MB). Pictures go with the prompt: as
                   app-server image inputs (data URLs), or with CODEX_MODE=exec as
                   ``--image`` files in a temporary folder of /tmp, removed after the run
                   → JSON Lines: Codex's events in the `codex exec --json` format, then
                     {"type": "moloko.exit", "code": N, "stderr": "<last lines>"}
  POST /v1/steer   {"thread_id": "...", "text": "..."} → {"steered": bool}: the owner's note
                   joins the turn in progress (false: no such turn; send it as the next one)

By default one long-lived ``codex app-server`` runs the turns (see below); CODEX_MODE=exec
runs ``codex exec`` once per prompt instead.
"""

from __future__ import annotations

import base64
import binascii
import collections
import contextlib
import fcntl
import hmac
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

CODEX = os.environ.get("CODEX_BIN", "codex")
WORKSPACES = Path(os.environ.get("CODEX_WORKSPACES", "/data/workspaces")).resolve()
TOKEN = os.environ.get("CODEX_SERVICE_TOKEN", "")
TIMEOUT = int(os.environ.get("CODEX_RUN_TIMEOUT_SECONDS", "3600"))
QUEUE_WAIT = int(os.environ.get("CODEX_QUEUE_WAIT_SECONDS", "1800"))
MAX_BODY = 32_000_000  # a prompt with its pictures (base64)
IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
MAX_IMAGES = 100
STDERR_KEEP = 2000

HOME = Path(os.environ.get("CODEX_HOME", "/codex-home"))
# The folder of the backend's chat calls (app/providers/codex_provider.py CHAT_FOLDER), made at
# start: in the service the workspaces are a folder of the home volume, not the agents' tasks.
CHAT_FOLDER = ".codex-chat"
# A per-task container (started by the sandbox runner) ends itself when no run has been in
# progress for this long; 0 = never (the long-lived service).
IDLE_EXIT = int(os.environ.get("CODEX_IDLE_EXIT_SECONDS", "0"))


class SignInLine:
    """One run at a time on the sign-in: OpenAI says one ``auth.json`` must not serve
    concurrent jobs. Across this service and the per-task containers that share its home
    volume: an flock on a file there, dropped by the kernel when its holder ends."""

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


_one_at_a_time = SignInLine(HOME / "moloko-run.lock")
# In a task's own container: the service's sign-in file, and the task's sessions folder.
SIGN_IN = SignInCopy(Path("/sign-in/auth.json"), HOME / "auth.json")
SESSIONS = Path("/sessions")
IDLE = Idle()
# Never echo anything that looks like a credential back (stderr goes to the backend's logs).
_SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]+|Bearer\s+\S+"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|m[cg][ct]_[A-Za-z0-9._-]{16,})"
)
# Where an older version kept the owner's GitHub token: removed at start (main).
OLD_GITHUB_FILE = HOME / "moloko-github.json"
# An API key in the environment would bill OpenAI per token instead of the ChatGPT plan.
_STRIPPED_ENV = (
    "CODEX_SERVICE_TOKEN",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "OPENAI_API_KEY",
    "CODEX_API_KEY",
)
API_KEY_REFUSED = (
    "Codex is signed in with an API key, not ChatGPT: those calls are billed per token and "
    "moloko cannot price them. Sign in with ChatGPT: docker compose exec codex codex login "
    "--device-auth"
)


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


def inside_workspaces(cwd: str) -> Path | None:
    """The run's folder: an existing directory under the workspaces volume, else None."""
    path = (WORKSPACES / cwd).resolve()
    if path != WORKSPACES and WORKSPACES not in path.parents:
        return None
    return path if path.is_dir() else None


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


def turn_input(prompt: str, images: list[dict[str, str]]) -> list[dict[str, Any]]:
    """The app-server's input of one turn: the prompt, then "Picture N:" and each picture."""
    items: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for n, image in enumerate(images, start=1):
        items.append({"type": "text", "text": f"Picture {n}:"})
        items.append({"type": "image", "url": f"data:{image['media_type']};base64,{image['data']}"})
    return items


def write_images(images: list[dict[str, str]]) -> tuple[str, list[str]]:
    """The pictures as files for `codex exec --image` (a new private folder of /tmp)."""
    folder = tempfile.mkdtemp(prefix="moloko-images-")
    paths = []
    for n, image in enumerate(images, start=1):
        path = os.path.join(folder, f"picture-{n}{IMAGE_TYPES[image['media_type']]}")
        with open(path, "wb") as f:
            f.write(base64.b64decode(image["data"]))
        paths.append(path)
    return folder, paths


def exec_command(
    model: str | None,
    thread_id: str | None,
    cwd: Path,
    images: list[str] | None = None,
    config: dict[str, Any] | None = None,
    own_tools: bool = True,
) -> list[str]:
    # exec's own options come before the `resume` subcommand
    cmd = [CODEX, "exec", "--json", "--skip-git-repo-check"]
    if own_tools:
        # the container is the sandbox: Codex's own (bubblewrap) cannot nest inside it
        cmd.append("--dangerously-bypass-approvals-and-sandbox")
    else:
        cmd += ["--sandbox", "read-only"]
    cmd += ["-C", str(cwd)]
    for key, value in (config or {}).items():
        cmd += ["-c", f"{key}={toml_value(value)}"]
    if model:
        cmd += ["-m", model]
    if thread_id:
        cmd += ["resume", thread_id]
    # after `resume` too: it has its own --image ("attach to the prompt sent after resuming");
    # the = form, as --image takes several values and would swallow the "-"
    cmd += [f"--image={path}" for path in images or ()]
    cmd.append("-")  # the prompt comes on stdin
    return cmd


def _codex(*args: str, timeout: int) -> subprocess.CompletedProcess[str]:
    """One short Codex command with fixed arguments (no input from requests)."""
    return subprocess.run(  # noqa: S603 — fixed program and arguments
        [CODEX, *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env=run_env(),
    )


def login_status() -> dict[str, Any]:
    try:
        done = _codex("login", "status", timeout=30)
        version = _codex("--version", timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return {"logged_in": False, "mode": None, "version": ""}
    said = (done.stdout + done.stderr).lower()
    mode = "chatgpt" if "chatgpt" in said else "api_key" if "api key" in said else None
    return {
        "logged_in": done.returncode == 0 and mode is not None,
        "mode": mode,
        "version": version,
    }


def list_models() -> list[dict[str, str]]:
    done = _codex("debug", "models", timeout=60)
    if done.returncode != 0:
        raise RuntimeError(redact(done.stderr.strip())[-300:] or "codex debug models failed")
    data = json.loads(done.stdout)
    models = data.get("models", data) if isinstance(data, dict) else data
    return [
        {"id": str(m["slug"]), "name": str(m.get("display_name") or m["slug"])}
        for m in models
        if isinstance(m, dict) and m.get("slug") and m.get("visibility", "list") == "list"
    ]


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
    """git's settings for one run, as environment variables: GitHub through moloko's proxy."""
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


def run_config(
    git: dict[str, str] | None, mcp: dict[str, str] | None, own_tools: bool = True
) -> dict[str, Any]:
    """Codex's config overrides for one run (dotted keys, as ``-c`` and app-server's
    ``config`` take them). The git settings go through ``shell_environment_policy.set``: Codex
    builds each command's environment itself and drops variables named like *KEY*/*TOKEN*, so
    the process environment would not reach git."""
    config: dict[str, Any] = {}
    if not own_tools:  # a plain reply: no shell, no web search (and a read-only sandbox)
        config.update(
            {"features.shell_tool": False, "features.unified_exec": False, "web_search": "disabled"}
        )
    if git is not None:
        config["shell_environment_policy.set"] = git_env(git)
    if mcp is not None:
        config.update(
            {
                "mcp_servers.moloko.url": mcp["url"],
                "mcp_servers.moloko.http_headers": {"Authorization": f"Bearer {mcp['key']}"},
                # moloko's own gate asks the owner (approvals); Codex must not refuse them
                "mcp_servers.moloko.default_tools_approval_mode": "approve",
            }
        )
    return config


def toml_value(value: Any) -> str:
    """A config value as TOML for ``codex exec -c`` (strings, booleans, flat tables)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(k)} = {toml_value(v)}" for k, v in value.items()) + "}"
    return json.dumps(str(value))  # a JSON string is a TOML basic string


def run_env() -> dict[str, str]:
    """Codex's own environment: no service token and no GitHub token, ever."""
    return {k: v for k, v in os.environ.items() if k not in _STRIPPED_ENV}


# --- `codex app-server` (sprint 22) -------------------------------------------------------------
# One long-lived Codex process speaking JSON-RPC over stdio (T3 Code drives Codex the same way):
# threads are started or resumed in it, a turn streams its items as they finish, the owner's
# notes join the running turn (`turn/steer`) and a stop interrupts the turn instead of killing
# Codex. Its notifications are translated into the events of `codex exec --json`, so the
# backend reads both modes alike. CODEX_MODE=exec goes back to one process per prompt.

MODE = os.environ.get("CODEX_MODE", "app-server")
RPC_TIMEOUT = 60.0


class AppServerError(Exception):
    pass


def _parse(line: str) -> dict[str, Any] | None:
    try:
        msg = json.loads(line)
    except ValueError:
        return None
    return msg if isinstance(msg, dict) else None


def exec_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """An app-server ThreadItem as the `codex exec --json` item the backend reads."""
    kind = item.get("type")
    if kind == "agentMessage":
        return {"type": "agent_message", "text": item.get("text", "")}
    if kind == "commandExecution":
        return {
            "type": "command_execution",
            "command": item.get("command", ""),
            "aggregated_output": item.get("aggregatedOutput") or "",
            "exit_code": item.get("exitCode"),
        }
    if kind == "fileChange":
        changes = []
        for change in item.get("changes") or []:
            if isinstance(change, dict):
                kind = change.get("kind")
                kind = kind.get("type", "") if isinstance(kind, dict) else str(kind or "")
                changes.append({"kind": kind, "path": change.get("path", "")})
        return {"type": "file_change", "changes": changes, "status": item.get("status")}
    if kind == "webSearch":
        return {"type": "web_search", "query": item.get("query", "")}
    if kind == "mcpToolCall":
        return {
            "type": "mcp_tool_call",
            "server": item.get("server", ""),
            "tool": item.get("tool", ""),
            "status": item.get("status"),
        }
    return None


def exec_usage(total: dict[str, Any], base: dict[str, Any] | None) -> dict[str, int]:
    """A turn's tokens: the thread's running total now minus the total before the turn."""

    def get(src: dict[str, Any] | None, key: str) -> int:
        return int((src or {}).get(key) or 0)

    return {
        "input_tokens": get(total, "inputTokens") - get(base, "inputTokens"),
        "cached_input_tokens": get(total, "cachedInputTokens") - get(base, "cachedInputTokens"),
        "output_tokens": get(total, "outputTokens") - get(base, "outputTokens"),
        "reasoning_output_tokens": get(total, "reasoningOutputTokens")
        - get(base, "reasoningOutputTokens"),
    }


class AppServer:
    """The `codex app-server` child: requests, their answers, and its notifications."""

    def __init__(self, command: list[str]) -> None:
        self.command = command
        self.proc: subprocess.Popen[str] | None = None
        self.write_lock = threading.Lock()
        self.next_id = 0
        self.answers: dict[int, queue.Queue[dict[str, Any]]] = {}
        self.events: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.stderr: collections.deque[str] = collections.deque(maxlen=200)  # its last lines
        # The turn in progress (one at a time, like every run): the owner's notes steer it.
        self.current: tuple[str, str] | None = None

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        if self.alive():
            return
        self.proc = subprocess.Popen(  # noqa: S603 — fixed program and arguments
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=run_env(),
            cwd=str(WORKSPACES),
            start_new_session=True,
        )
        self.events = queue.Queue()
        self.stderr = collections.deque(maxlen=200)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        threading.Thread(
            target=lambda p: self.stderr.extend(p.stderr or []), args=(self.proc,), daemon=True
        ).start()
        self.request("initialize", {"clientInfo": {"name": "moloko", "version": "1"}})
        self.notify("initialized")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            _kill(self.proc)

    def _read(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            msg = _parse(line)
            if msg is None:
                continue
            if "id" in msg and "method" not in msg:  # an answer to one of our requests
                rid = msg["id"]
                waiting = self.answers.pop(rid, None) if isinstance(rid, int) else None
                if waiting is not None:
                    waiting.put(msg)
            elif "id" in msg:  # Codex asks us (an approval): runs have none, so decline
                self._send({"id": msg["id"], "error": {"code": -32601, "message": "not supported"}})
            else:
                self.events.put(msg)
        self.events.put(None)  # Codex exited
        for waiting in list(self.answers.values()):
            waiting.put({"error": {"message": "codex app-server exited"}})

    def _send(self, msg: dict[str, Any]) -> None:
        if self.proc is None or self.proc.stdin is None:
            raise AppServerError("codex app-server is not running")
        with self.write_lock:
            try:
                self.proc.stdin.write(json.dumps(msg) + "\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise AppServerError("codex app-server is not running") from exc

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"method": method, **({"params": params} if params is not None else {})})

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        with self.write_lock:
            self.next_id += 1
            rid = self.next_id
        answer: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=1)
        self.answers[rid] = answer
        self._send({"id": rid, "method": method, "params": params})
        try:
            msg = answer.get(timeout=RPC_TIMEOUT)
        except queue.Empty:
            self.answers.pop(rid, None)
            raise AppServerError(f"{method}: no answer from codex app-server") from None
        if "error" in msg:
            raise AppServerError(f"{method}: {(msg['error'] or {}).get('message', 'failed')}")
        return dict(msg.get("result") or {})

    def steer(self, thread_id: str, text: str) -> bool:
        current = self.current
        if current is None or current[0] != thread_id or not self.alive():
            return False
        self.request(
            "turn/steer",
            {
                "threadId": current[0],
                "expectedTurnId": current[1],
                "input": [{"type": "text", "text": text}],
            },
        )
        return True


def thread_params(
    model: str | None, cwd: Path, config: dict[str, Any] | None = None, own_tools: bool = True
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "cwd": str(cwd),
        "approvalPolicy": "never",
        # The container is the sandbox: Codex's own (bubblewrap) cannot nest inside it.
        # A plain reply gets none of Codex's tools, and a read-only sandbox besides.
        "sandbox": "danger-full-access" if own_tools else "read-only",
    }
    if model:
        params["model"] = model
    if config:
        params["config"] = config
    return params


def run_turn(
    server: AppServer,
    emit: Callable[[dict[str, Any]], None],
    prompt: str,
    model: str | None,
    thread_id: str | None,
    cwd: Path,
    images: list[dict[str, str]] | None = None,
    config: dict[str, Any] | None = None,
    own_tools: bool = True,
) -> None:
    """One prompt as one turn, its notifications sent on as `codex exec --json` events."""
    server.start()
    while not server.events.empty():  # left from an earlier turn
        server.events.get_nowait()
    params = thread_params(model, cwd, config, own_tools)
    if thread_id:
        started = server.request("thread/resume", {"threadId": thread_id, **params})
    else:
        started = server.request("thread/start", params)
    thread = str((started.get("thread") or {}).get("id") or thread_id or "")
    emit({"type": "thread.started", "thread_id": thread})
    turn = server.request(
        "turn/start", {"threadId": thread, "input": turn_input(prompt, images or [])}
    )
    server.current = (thread, str((turn.get("turn") or {}).get("id") or ""))
    base: dict[str, Any] | None = None
    total: dict[str, Any] = {}
    deadline = time.monotonic() + TIMEOUT
    try:
        while True:
            try:
                msg = server.events.get(timeout=max(deadline - time.monotonic(), 0.1))
            except queue.Empty:
                raise AppServerError("the turn took too long") from None
            if msg is None:
                raise AppServerError("codex app-server exited")
            params_in = msg.get("params") or {}
            if params_in.get("threadId") not in (None, thread):
                continue
            method = msg.get("method")
            if method == "item/completed":
                item = exec_item(params_in.get("item") or {})
                if item is not None:
                    emit({"type": "item.completed", "item": item})
            elif method == "turn/plan/updated":  # Codex's update_plan: the task's checklist
                emit({"type": "moloko.plan", "plan": params_in.get("plan") or []})
            elif method == "thread/tokenUsage/updated":
                usage = params_in.get("tokenUsage") or {}
                total = dict(usage.get("total") or {})
                if base is None:  # the total before this turn's first model call
                    last = usage.get("last") or {}
                    base = {k: int(total.get(k) or 0) - int(last.get(k) or 0) for k in total}
            elif method == "error" and not params_in.get("willRetry"):
                message = str((params_in.get("error") or {}).get("message") or "Codex failed")
                emit({"type": "turn.failed", "error": {"message": message}})
                return
            elif method == "turn/completed":
                done = params_in.get("turn") or {}
                if done.get("status") == "completed":
                    emit({"type": "turn.completed", "usage": exec_usage(total, base)})
                else:
                    error = (done.get("error") or {}).get("message") or str(done.get("status"))
                    emit({"type": "turn.failed", "error": {"message": str(error)}})
                return
    except BaseException:
        # The backend went away (a stop, a pause) or the turn broke: end this turn, keep Codex.
        with contextlib.suppress(AppServerError):
            if server.alive() and server.current is not None:
                server.request(
                    "turn/interrupt",
                    {"threadId": server.current[0], "turnId": server.current[1]},
                )
        raise
    finally:
        server.current = None


SERVER = AppServer([CODEX, "app-server"])


class Handler(BaseHTTPRequestHandler):
    server_version = "moloko-codex"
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
        elif self.path == "/v1/models":
            try:
                self._json(HTTPStatus.OK, list_models())
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
                self._json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)[:300]})
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path == "/v1/steer":
            self._steer()
            return
        if self.path != "/v1/run":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if not self._authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "body required (at most 32 MB)"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            prompt = str(body["prompt"])
            cwd = inside_workspaces(str(body["cwd"]))
        except (KeyError, ValueError, TypeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "need cwd and prompt"})
            return
        try:
            images = parse_images(body.get("images"))
            config = run_config(
                parse_git(body.get("git")),
                parse_mcp(body.get("mcp")),
                own_tools=body.get("own_tools") is not False,
            )
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        own_tools = body.get("own_tools") is not False
        if cwd is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "cwd must be a folder of the workspaces"})
            return
        try:
            wait = min(int(body.get("wait_seconds") or QUEUE_WAIT), QUEUE_WAIT)
        except (TypeError, ValueError):
            wait = QUEUE_WAIT
        if login_status()["mode"] == "api_key":
            # Billed per token by OpenAI, with no price moloko could count (honest money).
            self._json(HTTPStatus.FORBIDDEN, {"error": API_KEY_REFUSED})
            return
        with IDLE.running():
            if not _one_at_a_time.acquire(timeout=wait):
                self._json(HTTPStatus.CONFLICT, {"error": "busy"})
                return
            try:
                args = (prompt, body.get("model"), body.get("thread_id"), cwd, images)
                if MODE == "exec":
                    self._run(*args, config=config, own_tools=own_tools)
                else:
                    self._run_turn(*args, config=config, own_tools=own_tools)
            finally:
                _one_at_a_time.release()

    def _steer(self) -> None:
        """The owner's note into the turn in progress (app-server mode only)."""
        if not self._authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length)) if 0 < length <= MAX_BODY else {}
            thread_id, text = str(body["thread_id"]), str(body["text"])
        except (KeyError, ValueError, TypeError, AttributeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "need thread_id and text"})
            return
        if MODE == "exec":
            self._json(HTTPStatus.OK, {"steered": False})
            return
        try:
            steered = SERVER.steer(thread_id, text)
        except AppServerError:
            steered = False  # the turn just ended: the backend sends the note as the next turn
        self._json(HTTPStatus.OK, {"steered": steered})

    def _run_turn(
        self,
        prompt: str,
        model: Any,
        thread_id: Any,
        cwd: Path,
        images: list[dict[str, str]] | None = None,
        *,
        config: dict[str, Any] | None = None,
        own_tools: bool = True,
    ) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def emit(event: dict[str, Any]) -> None:
            self._chunk(json.dumps(event) + "\n")

        code = 0
        try:
            try:
                run_turn(
                    SERVER,
                    emit,
                    prompt,
                    str(model) if model else None,
                    str(thread_id) if thread_id else None,
                    cwd,
                    images,
                    config,
                    own_tools,
                )
            except AppServerError as exc:
                code = 1
                emit({"type": "turn.failed", "error": {"message": redact(str(exc))[:500]}})
            tail = redact("".join(SERVER.stderr))[-STDERR_KEEP:]
            emit({"type": "moloko.exit", "code": code, "stderr": tail})
            self._chunk("")
        except (BrokenPipeError, ConnectionResetError):
            return  # the backend stopped the task: run_turn interrupted the turn

    def _run(
        self,
        prompt: str,
        model: Any,
        thread_id: Any,
        cwd: Path,
        images: list[dict[str, str]] | None = None,
        *,
        config: dict[str, Any] | None = None,
        own_tools: bool = True,
    ) -> None:
        folder, paths = write_images(images) if images else (None, [])

        def remove_images() -> None:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)

        try:
            self._run_exec(prompt, model, thread_id, cwd, paths, remove_images, config, own_tools)
        finally:
            remove_images()

    def _run_exec(
        self,
        prompt: str,
        model: Any,
        thread_id: Any,
        cwd: Path,
        images: list[str],
        finished: Callable[[], None],
        config: dict[str, Any] | None = None,
        own_tools: bool = True,
    ) -> None:
        cmd = exec_command(
            str(model) if model else None,
            str(thread_id) if thread_id else None,
            cwd,
            images,
            config,
            own_tools,
        )
        proc = subprocess.Popen(  # noqa: S603 — fixed program, arguments built above
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=run_env(),
            start_new_session=True,  # so a stop ends Codex and everything it started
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
            finished()  # the pictures are gone before the run is reported done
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


def _kill(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)


def main() -> None:
    # Without a token it still starts (healthy), but refuses every request but /v1/health.
    OLD_GITHUB_FILE.unlink(missing_ok=True)  # the owner's GitHub token no longer lives here
    with contextlib.suppress(OSError):  # read-only in a per-task container: no chat there
        (WORKSPACES / CHAT_FOLDER).mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):  # the task containers mount it (cli_runs.py)
        _one_at_a_time.path.touch()
    if IDLE_EXIT > 0:  # a task's own container: its threads in the task's sessions folder
        with contextlib.suppress(OSError):
            (HOME / "sessions").symlink_to(SESSIONS, target_is_directory=True)
        if SIGN_IN.shared.exists():
            SIGN_IN.sync()
            threading.Thread(target=SIGN_IN.keep, daemon=True).start()
    port = int(os.environ.get("CODEX_SERVICE_PORT", "8095"))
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
