"""An agent's task run by Claude Code works on the owner's private repositories with plain git:
clone and fetch through moloko's git proxy for allowed repositories, a push only with the
owner's approval (or a standing one for the repository), pull requests over the task's MCP —
and the GitHub token never reaches the CLI: not its environment, prompt, files or logs.

The real ``git`` client runs against the real proxy; github.com is a local bare repository
served by ``git http-backend``; the claude-code service is the backend-side fake of
``test_claude_code`` whose CLI turn runs the git commands while the task is running."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import threading
import uuid
from collections.abc import Awaitable, Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.claude_code_service import server
from app.integrations import github as gh
from app.integrations import github_git
from app.models.tooling import Approval, ToolCall
from app.services import agent_github
from tests.conftest import AppFactory, csrf_headers, drain, logged_in_client, make_client, run_agent
from tests.test_claude_code import AUTH, SIGNED_IN, TURN, _agent, _app, _run
from tests.test_claude_code import service as service

TOKEN = "gho_" + "t" * 36
BASIC = "Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


# --- a fake github.com: bare repositories over git http-backend, and the REST API -----------


class FakeGitHub:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.git_requests: list[str] = []
        self.auth: list[str | None] = []
        self.pulls: list[dict[str, Any]] = []

    def repo(self, name: str) -> Path:
        """A bare repository with one commit on main."""
        bare = self.root / f"{name}.git"
        work = self.root / "seed" / name
        work.mkdir(parents=True)
        git(work, "init", "-q", "-b", "main")
        (work / "README.md").write_text(f"# {name}\n")
        git(work, "add", ".")
        git(work, "commit", "-q", "-m", "first")
        bare.parent.mkdir(parents=True, exist_ok=True)
        git(self.root, "clone", "-q", "--bare", str(work), str(bare))
        return bare

    async def git(self, request: httpx2.Request) -> httpx2.Response:
        """github.com's smart HTTP, as git http-backend serves it (CGI)."""
        self.auth.append(request.headers.get("authorization"))
        public = "/public" in request.url.path
        if request.headers.get("authorization") != BASIC and not public:
            return httpx2.Response(401, text="auth required")
        body = await request.aread()
        path = request.url.path
        self.git_requests.append(f"{request.method} {path}")
        env = {
            "PATH": os.environ["PATH"],
            "GIT_PROJECT_ROOT": str(self.root),
            "GIT_HTTP_EXPORT_ALL": "1",
            "PATH_INFO": path,
            "QUERY_STRING": request.url.query.decode(),
            "REQUEST_METHOD": request.method,
            "CONTENT_TYPE": request.headers.get("content-type", ""),
            "CONTENT_LENGTH": str(len(body)),
            "REMOTE_USER": "octo",  # lets http-backend take pushes
            "REMOTE_ADDR": "127.0.0.1",
        }
        if request.headers.get("git-protocol"):
            env["GIT_PROTOCOL"] = request.headers["git-protocol"]
        if request.headers.get("content-encoding"):
            env["HTTP_CONTENT_ENCODING"] = request.headers["content-encoding"]
        proc = await asyncio.create_subprocess_exec(
            "git",
            "http-backend",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        out, _ = await proc.communicate(body)
        head, _, payload = out.partition(b"\r\n\r\n")
        status, headers = 200, {}
        for line in head.decode().split("\r\n"):
            key, _, value = line.partition(": ")
            if key.lower() == "status":
                status = int(value.split()[0])
            elif key:
                headers[key] = value
        return httpx2.Response(status, headers=headers, content=payload)

    def api(self, request: httpx2.Request) -> httpx2.Response:
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        path = request.url.path
        if path == "/user":
            return httpx2.Response(200, json={"login": "octo"})
        if path == "/repos/me/app/pulls" and request.method == "POST":
            self.pulls.append(json.loads(request.content))
            return httpx2.Response(
                201, json={"number": 8, "html_url": "https://github.com/me/app/pull/8"}
            )
        return httpx2.Response(404, json={"message": "Not Found"})


def git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(  # noqa: S603 — fixed program, test arguments
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV, **(env or {})},
        timeout=60,
        check=False,
    )
    if done.returncode != 0:
        raise GitFailed(done.stderr)
    return done.stdout


class GitFailed(Exception):
    pass


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    fake = FakeGitHub(tmp_path / "github")
    fake.root.mkdir()
    monkeypatch.setattr(github_git, "TRANSPORT", httpx2.MockTransport(fake.git))
    monkeypatch.setattr(gh, "TRANSPORT", httpx2.MockTransport(fake.api))
    return fake


# --- the CLI's way to the backend: a real HTTP port in front of the test's app -------------


class Bridge:
    """A local HTTP server whose requests the app answers on the test's event loop, so the
    real git client (in a thread) can talk to the app while the test awaits it."""

    def __init__(self, app: FastAPI, loop: asyncio.AbstractEventLoop) -> None:
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def _relay(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                assert "chunked" not in (self.headers.get("Transfer-Encoding") or "")
                body = self.rfile.read(length) if length else b""
                headers = {k: v for k, v in self.headers.items() if k.lower() != "host"}
                future = asyncio.run_coroutine_threadsafe(
                    bridge.call(self.command, self.path, headers, body), loop
                )
                status, out_headers, content = future.result(timeout=120)
                self.send_response(status)
                for key, value in out_headers:
                    if key.lower() not in ("content-length", "transfer-encoding", "connection"):
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            do_GET = do_POST = _relay

        self.app = app
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    async def call(
        self, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> tuple[int, list[tuple[str, str]], bytes]:
        async with make_client(self.app) as cli:
            resp = await cli.request(method, path, headers=headers, content=body)
        return resp.status_code, list(resp.headers.items()), resp.content


@pytest.fixture
def bridge_factory() -> Iterator[Callable[[FastAPI], Bridge]]:
    made: list[Bridge] = []

    def make(app: FastAPI) -> Bridge:
        made.append(Bridge(app, asyncio.get_running_loop()))
        return made[-1]

    yield make
    for b in made:
        b.httpd.shutdown()


def cli_env(body: dict[str, Any], bridge: Bridge) -> dict[str, str]:
    """The git part of the environment the claude-code service gives the CLI for this run,
    pointed at the bridge instead of http://backend:8000."""
    run_git = dict(body["git"])
    run_git["url"] = run_git["url"].replace("http://backend:8000", bridge.url)
    parsed = server.parse_git(run_git)
    assert parsed is not None
    return server.git_env(parsed)


def fake_service(turn: Callable[[dict[str, Any]], Awaitable[None]]) -> Any:
    """The claude-code service: each CLI turn runs ``turn`` (git commands) while the task runs."""

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path in ("/v1/status", "/v1/check", "/v1/logout"):
            return httpx2.Response(200, json=SIGNED_IN)
        body = json.loads(await request.aread())
        await turn(body)
        lines = "".join(json.dumps(e) + "\n" for e in TURN)
        return httpx2.Response(200, text=lines, headers={"content-type": "application/x-ndjson"})

    return httpx2.MockTransport(handler)


async def git_app(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transport: Any
) -> FastAPI:
    from app.runtimes import native

    app = await _app(app_factory, tmp_path, monkeypatch, transport)
    app.state.settings.agent_git_approval_wait_seconds = 0  # git is told at once to try later
    # the run starts as if the agent still had full access (coder takes it away)
    monkeypatch.setattr(native, "check_cli_model", lambda agent, kind: None)
    return app


async def connect(client: httpx.AsyncClient, repos: list[str]) -> None:
    resp = await client.put(
        "/api/v1/integrations/github",
        json={"token": TOKEN, "allowed_repos": repos},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text


async def coder(client: httpx.AsyncClient, tools: list[str]) -> dict[str, Any]:
    """A Claude Code agent with ``tools`` and without full access: the gate as it stands for an
    agent whose full access is taken away while its task runs (its key stays good until the
    run ends; git_app lets the run start without full access)."""
    from tests.test_full_access import full_access_for_all

    agent = await _agent(client)
    assert (await full_access_for_all(client, enabled=False)).status_code == 200
    resp = await client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"allowed_tools": tools},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


async def pending(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    resp = await client.get("/api/v1/approvals", params={"status": "pending"})
    return list(resp.json())


async def push(cwd: Path, env: dict[str, str], *refspec: str) -> str:
    try:
        await asyncio.to_thread(git, cwd, "push", "origin", *refspec, env=env)
    except GitFailed as exc:
        return str(exc)
    return ""


async def test_a_claude_code_task_clones_a_private_repo_and_pushes_only_with_approval(
    app_factory: AppFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    github: FakeGitHub,
    bridge_factory: Callable[[FastAPI], Bridge],
) -> None:
    bare = github.repo("me/app")
    github.repo("me/other")
    github.repo("me/public")
    seen: dict[str, Any] = {}
    state: dict[str, Any] = {}

    async def turn(body: dict[str, Any]) -> None:
        seen["body"] = body
        client: httpx.AsyncClient = state["client"]
        env = cli_env(body, state["bridge"])
        ws = tmp_path / "ws" / body["cwd"]
        seen["env"], seen["ws"] = env, ws
        # Clone with the plain GitHub URL: the private repository arrives.
        await asyncio.to_thread(git, ws, "clone", "-q", "https://github.com/me/app.git", env=env)
        repo = ws / "app"
        assert (repo / "README.md").read_text() == "# me/app\n"
        # A repository the owner did not allow: refused, with the reason.
        with pytest.raises(GitFailed, match="not in the repositories the owner allowed"):
            await asyncio.to_thread(git, ws, "clone", "https://github.com/me/other.git", env=env)
        # A public repository outside the allow-list clones without the token; no push there.
        github.auth.clear()
        await asyncio.to_thread(git, ws, "clone", "-q", "https://github.com/me/public", env=env)
        assert github.auth and set(github.auth) == {None}
        pub = ws / "public"
        await asyncio.to_thread(git, pub, "commit", "-q", "--allow-empty", "-m", "x", env=env)
        assert "not in the repositories" in await push(pub, env, "HEAD:x")
        # A commit on a branch, pushed: it waits for the owner (one card, however many tries).
        (repo / "fix.txt").write_text("fixed\n")
        await asyncio.to_thread(git, repo, "add", ".")
        await asyncio.to_thread(git, repo, "commit", "-q", "-m", "fix", env=env)
        sha = (await asyncio.to_thread(git, repo, "rev-parse", "HEAD")).strip()
        for _ in range(2):
            out = await push(repo, env, "HEAD:fix/one")
            assert "remote rejected" in out and "owner's approval" in out, out
        [card] = await pending(client)
        assert card["tool_name"] == "github_push" and card["always"] == ["me/app"]
        assert card["args"] == {"repo": "me/app", "branches": {"fix/one": sha}}
        assert "fix/one" not in git(bare, "branch")
        # Approved, and «больше не спрашивать» for me/app: the push goes through.
        headers = await csrf_headers(client)
        resp = await client.post(
            f"/api/v1/approvals/{card['id']}/approve", json={"always": True}, headers=headers
        )
        assert resp.status_code == 200, resp.text
        assert await push(repo, env, "HEAD:fix/one") == ""
        assert git(bare, "rev-parse", "fix/one").strip() == sha
        # The next push to me/app needs no card: the standing approval covers the repository.
        (repo / "fix.txt").write_text("fixed again\n")
        await asyncio.to_thread(git, repo, "commit", "-q", "-am", "again", env=env)
        assert await push(repo, env, "HEAD:fix/one") == ""
        assert await pending(client) == []
        # Deleting a branch and pushing a tag are refused.
        assert "deleting a branch" in await push(repo, env, ":fix/one")
        await asyncio.to_thread(git, repo, "tag", "v1")
        assert "only branches" in await push(repo, env, "v1")
        state["sha"] = (await asyncio.to_thread(git, repo, "rev-parse", "HEAD")).strip()

    app = await git_app(app_factory, tmp_path, monkeypatch, fake_service(turn))
    async with logged_in_client(app) as client:
        state["client"], state["bridge"] = client, bridge_factory(app)
        await connect(client, ["me/app"])
        agent = await coder(client, ["github_commit_files", "github_create_pull_request"])
        task_id = (await run_agent(client, agent["id"], "Почини README")).json()["task"]["id"]
        await drain(app, app.state.queue)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert task["status"] == "completed", task
    assert git(bare, "rev-parse", "fix/one").strip() == state["sha"]

    body, env, ws = seen["body"], seen["env"], seen["ws"]
    # The CLI got the proxy and a task key, and was told how to use them; never the token.
    assert body["git"]["url"] == "http://backend:8000/api/v1/git"
    assert body["git"]["key"].startswith("mgt_") and body["git"]["name"] == "octo"
    assert body["mcp"]["key"] == body["git"]["key"]
    assert "git clone https://github.com/" in body["prompt"] and "gh auth" in body["prompt"]
    assert TOKEN not in json.dumps(body)
    assert not any(TOKEN in v for v in env.values())
    for path in ws.rglob("*"):
        if path.is_file():
            assert TOKEN.encode() not in path.read_bytes(), path
    assert body["git"]["key"] not in (ws / "app" / ".git" / "config").read_text()

    # The pushes are on record: tool calls and their approval.
    async with app.state.db.sessionmaker() as db:
        calls = list(
            (
                await db.execute(select(ToolCall).where(ToolCall.tool_name == "github_push"))
            ).scalars()
        )
        approvals = list((await db.execute(select(Approval))).scalars())
    assert sorted(c.status for c in calls) == ["succeeded", "succeeded"], [
        (c.status, c.decision, c.args) for c in calls
    ]
    assert [a.status for a in approvals] == ["approved"] and approvals[0].used_at is not None

    # The task is over: its key opens nothing any more.
    bridge = state["bridge"]
    with pytest.raises(GitFailed, match="not running any more"):
        await asyncio.to_thread(git, ws / "app", "fetch", env=env)
    assert bridge  # keep the bridge alive until here


async def info_refs(app: FastAPI, key: str | None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    async with make_client(app) as cli:  # no cookies: git is not the owner's browser
        return await cli.get(
            "/api/v1/git/github.com/me/app.git/info/refs",
            params={"service": "git-upload-pack"},
            headers=headers,
        )


async def test_the_git_proxy_takes_only_a_live_key_of_a_running_task(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    github.repo("me/app")
    app = await git_app(app_factory, tmp_path, monkeypatch, fake_service(_nothing))
    settings = app.state.settings
    async with logged_in_client(app) as client:
        await connect(client, ["me/app"])
        # the owner's session cookie is not enough: the proxy wants a task's key
        assert (await client.get("/api/v1/git/github.com/me/app/info/refs")).status_code == 401
    nobody = agent_github.TaskKey(uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    good = agent_github.mint_key(settings, nobody)
    forged = good[:-3] + ("aaa" if not good.endswith("aaa") else "bbb")
    expired = agent_github.mint_key(settings, nobody, now=0)
    chat_key = "mcc_" + "x" * 40
    for key in (None, forged, expired, chat_key):
        resp = await info_refs(app, key)
        assert resp.status_code == 401 and "key is missing, forged or expired" in resp.text
    # A well-signed key of no running task: refused too.
    resp = await info_refs(app, good)
    assert resp.status_code == 403 and "does not belong to a task" in resp.text
    assert github.git_requests == []  # nothing reached GitHub


async def _nothing(body: dict[str, Any]) -> None:
    return None


async def test_a_push_of_an_agent_that_may_not_publish_is_denied_and_a_pr_waits_for_approval(
    app_factory: AppFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    github: FakeGitHub,
    bridge_factory: Callable[[FastAPI], Bridge],
) -> None:
    from tests.test_chat_github import mcp

    bare = github.repo("me/app")
    state: dict[str, Any] = {}

    async def turn(body: dict[str, Any]) -> None:
        client: httpx.AsyncClient = state["client"]
        app: FastAPI = state["app"]
        env = cli_env(body, state["bridge"])
        ws = tmp_path / "ws" / body["cwd"]
        await asyncio.to_thread(git, ws, "clone", "-q", "https://github.com/me/app", env=env)
        repo = ws / "app"
        await asyncio.to_thread(git, repo, "commit", "-q", "--allow-empty", "-m", "x", env=env)
        out = await push(repo, env, "HEAD:feature")
        assert "may not use this tool" in out or "not allowed to use" in out, out
        assert await pending(client) == []
        assert "feature" not in git(bare, "branch")
        # The pull request over the task's MCP: the same key, the owner's approval first.
        key = body["mcp"]["key"]
        listed = (await mcp(app, key, "tools/list")).json()["result"]["tools"]
        assert "github_create_pull_request" in {t["name"] for t in listed}
        args = {"repo": "me/app", "head": "feature", "base": "main", "title": "Fix"}
        call = {"name": "github_create_pull_request", "arguments": args}
        first = (await mcp(app, key, "tools/call", call)).json()["result"]
        assert first["isError"] and "owner's approval" in first["content"][0]["text"]
        [card] = await pending(client)
        assert card["tool_name"] == "github_create_pull_request"
        assert github.pulls == []
        headers = await csrf_headers(client)
        await client.post(f"/api/v1/approvals/{card['id']}/approve", headers=headers)
        done = (await mcp(app, key, "tools/call", call)).json()["result"]
        assert not done["isError"] and "pull/8" in done["content"][0]["text"]
        assert github.pulls == [{"head": "feature", "base": "main", "title": "Fix", "body": ""}]
        # Another repository: refused before anything is asked.
        other = {"name": "github_create_pull_request", "arguments": {**args, "repo": "me/x"}}
        refused = (await mcp(app, key, "tools/call", other)).json()["result"]
        assert refused["isError"] and "allowed" in refused["content"][0]["text"]

    app = await git_app(app_factory, tmp_path, monkeypatch, fake_service(turn))
    async with logged_in_client(app) as client:
        state["client"], state["app"], state["bridge"] = client, app, bridge_factory(app)
        await connect(client, ["me/app"])
        agent = await coder(client, ["github_create_pull_request"])  # no github_commit_files
        task_id = (await run_agent(client, agent["id"], "PR")).json()["task"]["id"]
        await drain(app, app.state.queue)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
        assert task["status"] == "completed"


def test_the_service_points_git_at_moloko_and_never_holds_a_token(
    service: str, tmp_path: Path
) -> None:
    key = "mgt_" + "k" * 40
    git_proxy = {"url": "http://backend:8000/api/v1/git", "key": key, "name": "octo"}
    _run(service, prompt="Почини", git=git_proxy)
    env = dict(
        line.split("=", 1) for line in (tmp_path / "env").read_text().splitlines() if "=" in line
    )
    config = [
        (env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"])
        for i in range(int(env["GIT_CONFIG_COUNT"]))
    ]
    base = "http://backend:8000/api/v1/git"
    assert (f"url.{base}/github.com/.insteadOf", "https://github.com/") in config
    assert (f"url.{base}/github.com/.insteadOf", "git@github.com:") in config
    assert (f"http.{base}/.extraHeader", f"Authorization: Bearer {key}") in config
    assert ("user.email", "octo@users.noreply.github.com") in config
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    # no GitHub token of any kind, no credential helper; the key is not in the prompt
    assert not any(k in env for k in ("GH_TOKEN", "GITHUB_TOKEN"))
    assert not any("credential" in k for k, _ in config)
    assert key not in (tmp_path / "stdin").read_text()
    _run(service, prompt="Hello")
    assert "GIT_CONFIG_COUNT" not in (tmp_path / "env").read_text()
    for bad in (
        {**git_proxy, "url": "file:///etc"},
        {**git_proxy, "key": "a b"},
        {**git_proxy, "name": "bad name"},
        "x",
    ):
        resp = httpx.post(
            f"{service}/v1/run", headers=AUTH, json={"cwd": "task1", "prompt": "x", "git": bad}
        )
        assert resp.status_code == 400, bad
