"""The backend's side of the `claude-code` service (app/claude_code_service/server.py): Anthropic's
Claude Code CLI signed in with the owner's Claude subscription (issue #63). The backend never
holds the sign-in; it only asks whether it works. The token between backend and service is never
logged; prompts are never logged either."""

from __future__ import annotations

import copy
import json
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import httpx2

from app.core.config import Settings
from app.providers.base import ErrorKind, ImagePart, ProviderError, RemoteTools

PROVIDER = "claude_code"
State = Literal["off", "unreachable", "not_signed_in", "signed_in", "expired", "error"]


@dataclass(frozen=True)
class ClaudeCodeStatus:
    state: State
    method: str | None  # how the CLI is signed in ("claude.ai", "oauth_token", …)
    version: str
    expires_at: str | None
    checked_at: datetime | None  # the last real check (or a run that hit a sign-in error)
    error: str | None


def state_of(data: dict[str, Any]) -> ClaudeCodeStatus:
    """The service's answer as one of the states the owner sees. A failed last check means the
    sign-in no longer works: «expired» when Anthropic refused it, else «error»."""
    last = data.get("last_check") if isinstance(data.get("last_check"), dict) else None
    checked_at = datetime.fromtimestamp(int(last["at"]), UTC) if last and last.get("at") else None
    error = (str(last.get("error") or "")[:300] or None) if last else None
    state: State
    if not data.get("logged_in"):
        state = "not_signed_in"
    elif last and not last.get("ok"):
        low = (error or "").lower()
        refused = any(
            w in low for w in ("401", "403", "authenticat", "expired", "invalid", "login")
        )
        state = "expired" if refused else "error"
    else:
        state = "signed_in"
    return ClaudeCodeStatus(
        state=state,
        method=str(data["method"]) if data.get("method") else None,
        version=str(data.get("version") or ""),
        expires_at=str(data["expires_at"]) if data.get("expires_at") else None,
        checked_at=checked_at,
        error=error if state != "signed_in" else None,
    )


def _offline(state: State) -> ClaudeCodeStatus:
    return ClaudeCodeStatus(state, None, "", None, None, None)


class ClaudeCodeClient:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.url = settings.claude_code_url.rstrip("/") if settings.claude_code_url else None
        token = settings.claude_code_service_token
        self._headers = {"Authorization": f"Bearer {token.get_secret_value()}"} if token else {}
        self._timeout = settings.claude_code_run_timeout_seconds
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self.url is not None

    def at(self, url: str, token: str) -> ClaudeCodeClient:
        """This client for an agent's task: its own copy of the service, which sees only
        that task's folder (app/sandbox/cli_runs.py)."""
        other = copy.copy(self)
        other.url = url
        other._headers = {"Authorization": f"Bearer {token}"}
        return other

    async def ready(self) -> bool:
        try:
            async with self._client(5) as client:
                return (await client.get("/v1/health")).status_code == 200
        except httpx2.HTTPError:
            return False

    def _client(self, timeout: float) -> httpx2.AsyncClient:
        if self.url is None:
            raise ProviderError(
                "unavailable", "Claude Code is not set up (CLAUDE_CODE_URL)", provider=PROVIDER
            )
        return httpx2.AsyncClient(
            base_url=self.url,
            headers=self._headers,
            timeout=httpx2.Timeout(timeout, connect=10),
            transport=self._transport,
        )

    async def _ask(self, method: str, path: str, wait: float) -> ClaudeCodeStatus:
        if self.url is None:
            return _offline("off")
        try:
            async with self._client(wait) as client:
                resp = await client.request(method, path)
            data = resp.json() if resp.status_code == 200 else None
        except (httpx2.HTTPError, ValueError):
            data = None
        if not isinstance(data, dict):
            return _offline("unreachable")
        return state_of(data)

    async def status(self) -> ClaudeCodeStatus:
        return await self._ask("GET", "/v1/status", 40)

    async def check(self) -> ClaudeCodeStatus:
        """One tiny real call through the owner's plan: does the sign-in work right now?"""
        return await self._ask("POST", "/v1/check", 150)

    async def warm(self, *, cwd: str, model: str | None) -> bool:
        """Have a fast run ready (voice mode opened); False when the service did not take it."""
        if self.url is None:
            return False
        try:
            async with self._client(10) as client:
                resp = await client.post("/v1/warm", json={"cwd": cwd, "model": model})
        except httpx2.HTTPError:
            return False
        return resp.status_code == 200

    async def logout(self) -> ClaudeCodeStatus:
        return await self._ask("POST", "/v1/logout", 40)

    async def run(
        self,
        *,
        cwd: str,
        prompt: str,
        model: str | None,
        session_id: str | None,
        wait_seconds: int | None = None,
        partial: bool = False,
        fast: bool = False,
        own_tools: bool = True,
        images: Sequence[ImagePart] = (),
        mcp: RemoteTools | None = None,
        git: RemoteTools | None = None,
        git_user: str | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Claude Code's events (``--output-format stream-json``), then
        ``{"type": "moloko.exit", ...}``. Leaving the iteration early (a stop) ends the run.
        ``partial``: the text streams as it is written; ``fast``: a spoken answer (server.py);
        ``mcp``: moloko's tools the CLI may call (a chat answer's GitHub reads, a task's
        GitHub tools); ``git``: moloko's git proxy and the task's key, ``git_user`` the
        owner's GitHub login for commits (services/agent_github.py)."""
        body: dict[str, Any] = {
            "cwd": cwd,
            "prompt": prompt,
            "model": model,
            "session_id": session_id,
        }
        if partial:
            body["partial"] = True
        if fast:
            body["fast"] = True
        if not own_tools:  # a plain model reply: no shell, no files (server.py)
            body["own_tools"] = False
        if wait_seconds is not None:
            body["wait_seconds"] = wait_seconds
        if mcp is not None:  # moloko's tools for this run (MCP over HTTP)
            body["mcp"] = {"url": mcp.url, "key": mcp.key}
        if git is not None:  # git through moloko's proxy (an agent's task)
            body["git"] = {"url": git.url, "key": git.key, "name": git_user}
        if images:  # the pictures of the prompt, after its text
            body["images"] = [{"media_type": i.media_type, "data": i.data_b64} for i in images]
        try:
            async with (
                self._client(self._timeout + 60) as client,
                client.stream("POST", "/v1/run", json=body) as resp,
            ):
                if resp.status_code != 200:
                    detail = (await resp.aread()).decode(errors="replace")[:200]
                    kinds: dict[int, ErrorKind] = {401: "auth_failed", 409: "busy"}
                    kind = kinds.get(resp.status_code, "unavailable")
                    raise ProviderError(kind, detail, provider=PROVIDER)
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(event, dict):
                        yield event
        except httpx2.HTTPError as exc:
            raise ProviderError("unavailable", str(exc)[:200], provider=PROVIDER) from None
