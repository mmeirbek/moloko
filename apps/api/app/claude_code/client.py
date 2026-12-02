"""The backend's side of the `claude-code` service (app/claude_service/server.py): Anthropic's
Claude Code CLI signed in with the owner's own Claude subscription (owner's decision
2026-12-02). The token between them is never logged; prompts are never logged either. The
sign-in itself never leaves that service."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx2

from app.core.config import Settings
from app.providers.base import ErrorKind, ProviderError

PROVIDER = "claude_code"


@dataclass(frozen=True)
class ClaudeCodeStatus:
    configured: bool  # CLAUDE_CODE_URL is set
    reachable: bool
    logged_in: bool
    mode: str | None  # "subscription" | "api_key"
    version: str
    expires_at: str | None = None  # when the sign-in ends (sign in again before)


class ClaudeCodeClient:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        url = settings.claude_code_url
        self.url = url.rstrip("/") if url else None
        token = settings.claude_code_service_token
        self._headers = {"Authorization": f"Bearer {token.get_secret_value()}"} if token else {}
        self._timeout = settings.claude_code_run_timeout_seconds
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self.url is not None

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

    async def status(self) -> ClaudeCodeStatus:
        if self.url is None:
            return ClaudeCodeStatus(False, False, False, None, "")
        try:
            async with self._client(40) as client:
                resp = await client.get("/v1/status")
            data = resp.json() if resp.status_code == 200 else {}
        except (httpx2.HTTPError, ValueError):
            return ClaudeCodeStatus(True, False, False, None, "")
        return ClaudeCodeStatus(
            True,
            resp.status_code == 200,
            bool(data.get("logged_in")),
            data.get("mode"),
            str(data.get("version") or ""),
            data.get("expires_at"),
        )

    async def set_github(self, token: str | None, login: str | None) -> None:
        try:
            async with self._client(20) as client:
                resp = await client.put("/v1/github", json={"token": token, "login": login})
        except httpx2.HTTPError as exc:
            raise ProviderError("unavailable", str(exc)[:200], provider=PROVIDER) from None
        if resp.status_code != 200:
            raise ProviderError(
                "unavailable", f"claude-code /v1/github: {resp.status_code}", provider=PROVIDER
            )

    async def run(
        self,
        *,
        cwd: str,
        prompt: str,
        model: str | None,
        session_id: str | None,
        wait_seconds: int | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Claude Code's stream-json events, then ``{"type": "moloko.exit", ...}``. Leaving the
        iteration early (a stop) ends the run in the service."""
        body: dict[str, Any] = {
            "cwd": cwd,
            "prompt": prompt,
            "model": model,
            "session_id": session_id,
        }
        if wait_seconds is not None:
            body["wait_seconds"] = wait_seconds
        try:
            async with (
                self._client(self._timeout + 60) as client,
                client.stream("POST", "/v1/run", json=body) as resp,
            ):
                if resp.status_code != 200:
                    detail = (await resp.aread()).decode(errors="replace")[:200]
                    kind: ErrorKind = "auth_failed" if resp.status_code == 401 else "unavailable"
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
