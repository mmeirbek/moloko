"""«Войти через GitHub»: the OAuth device flow (RFC 8628) against the owner's own OAuth App.

Only a Client ID is needed (no secret), also to renew an expiring token: GitHub wants the client
secret only for tokens that did not come from the device flow. Exactly these two URLs are
called; like the REST API host they are pinned here, so no setting can send a device code or
token elsewhere."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx2

from app.core.config import Settings
from app.integrations import github as gh

DEVICE_CODE_URL = "https://github.com/login/device/code"
ACCESS_TOKEN_ENDPOINT = "https://github.com/login/oauth/access_token"  # noqa: S105 — a URL
VERIFICATION_URI = "https://github.com/login/device"
GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"
# repo: read and write the owner's repositories, private ones too (issues and pull requests
# included); workflow: commits that touch .github/workflows. Nothing else: no read:org,
# no admin, no delete_repo.
SCOPES = "repo workflow"
SLOW_DOWN_STEP = 5  # seconds GitHub asks to add on slow_down (RFC 8628 §3.5)

_ERRORS = {
    "incorrect_client_credentials": "GitHub does not know this Client ID. Check it in Settings.",
    "device_flow_disabled": "Device Flow is off for this OAuth App: turn on «Enable Device "
    "Flow» in its settings on GitHub.",
    "unsupported_grant_type": "GitHub refused the sign-in request.",
    "incorrect_device_code": "GitHub did not recognise this sign-in. Start again.",
}


@dataclass
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


@dataclass
class TokenAnswer:
    """One poll's answer: a token, or the RFC 8628 error code (``authorization_pending``…)."""

    access_token: str | None = None
    scope: str = ""
    # Expiring tokens (GitHub's default for new OAuth Apps): seconds the access token and the
    # refresh token live. A refresh returns a new pair; the old refresh token stops working.
    expires_in: int | None = None
    refresh_token: str | None = None
    refresh_token_expires_in: int | None = None
    error: str | None = None
    interval: int | None = None  # the new interval GitHub sends with slow_down


def error_text(code: str) -> str:
    return _ERRORS.get(code, f"GitHub refused the sign-in ({code[:60]}).")


async def _post(settings: Settings, url: str, data: dict[str, str]) -> dict[str, Any]:
    try:
        async with httpx2.AsyncClient(
            transport=gh.TRANSPORT, timeout=settings.integration_timeout_seconds
        ) as client:
            resp = await client.post(
                url, data=data, headers={"Accept": "application/json", "User-Agent": "moloko"}
            )
    except httpx2.HTTPError:
        raise gh.GitHubError("GitHub cannot be reached right now.") from None
    try:
        body = resp.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise gh.GitHubError(f"GitHub answered HTTP {resp.status_code}.")
    if resp.status_code == 404:  # an unknown client_id on /login/device/code
        raise gh.GitHubError(error_text("incorrect_client_credentials"))
    return body


async def request_device_code(settings: Settings, client_id: str) -> DeviceCode:
    body = await _post(settings, DEVICE_CODE_URL, {"client_id": client_id, "scope": SCOPES})
    if body.get("error"):
        raise gh.GitHubError(error_text(str(body["error"])))
    try:
        return DeviceCode(
            device_code=str(body["device_code"]),
            user_code=str(body["user_code"]),
            # shown as a link: only GitHub's own page, whatever the answer says
            verification_uri=VERIFICATION_URI,
            expires_in=int(body.get("expires_in") or 900),
            interval=max(int(body.get("interval") or 5), 1),
        )
    except (KeyError, TypeError, ValueError):
        raise gh.GitHubError("GitHub sent an unexpected answer.") from None


async def poll_token(settings: Settings, client_id: str, device_code: str) -> TokenAnswer:
    body = await _post(
        settings,
        ACCESS_TOKEN_ENDPOINT,
        {"client_id": client_id, "device_code": device_code, "grant_type": GRANT_TYPE},
    )
    return _answer(body)


async def refresh_token(settings: Settings, client_id: str, refresh: str) -> TokenAnswer:
    body = await _post(
        settings,
        ACCESS_TOKEN_ENDPOINT,
        {"client_id": client_id, "grant_type": "refresh_token", "refresh_token": refresh},
    )
    return _answer(body)


def _seconds(value: object) -> int | None:
    return int(value) if isinstance(value, int | str) and str(value).isdigit() else None


def _answer(body: dict[str, Any]) -> TokenAnswer:
    if body.get("access_token"):
        return TokenAnswer(
            access_token=str(body["access_token"]),
            scope=str(body.get("scope", "")),
            expires_in=_seconds(body.get("expires_in")),
            refresh_token=str(body["refresh_token"]) if body.get("refresh_token") else None,
            refresh_token_expires_in=_seconds(body.get("refresh_token_expires_in")),
        )
    return TokenAnswer(
        error=str(body.get("error") or "unknown"), interval=_seconds(body.get("interval"))
    )
