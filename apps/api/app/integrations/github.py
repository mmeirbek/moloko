"""GitHub REST API client (spec 15.6). Fine-grained personal access token, stored
encrypted; the API host is pinned (an environment variable can't redirect the token)."""

from __future__ import annotations

import base64
import contextlib
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.crypto import DecryptionFailed, EncryptionUnavailable, secret_box
from app.models.tooling import Integration

API = "https://api.github.com"
ARCHIVE_HOSTS = frozenset({"codeload.github.com"})  # where /tarball redirects to
# Where a job's log download redirects to (a short-lived signed URL).
LOG_HOST_SUFFIXES = (".actions.githubusercontent.com", ".blob.core.windows.net")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
CREATE_REPO_PATH = re.compile(r"^/(user|orgs/[A-Za-z0-9-]+)/repos$")
BRANCH_RE = re.compile(r"^(?!/)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]{1,200}(?<!/)(?<!\.lock)$")

TRANSPORT: httpx2.AsyncBaseTransport | None = None  # tests


class GitHubError(Exception):
    """A user-facing GitHub problem (safe to show; never contains the token)."""


@dataclass
class GitHubAccess:
    token: str
    allowed_repos: list[str] = field(default_factory=list)

    def repo_allowed(self, repo: str) -> bool:
        return not self.allowed_repos or repo.lower() in {r.lower() for r in self.allowed_repos}


async def load_integration(db: AsyncSession, user_id: uuid.UUID) -> Integration | None:
    return (
        await db.execute(
            select(Integration).where(Integration.user_id == user_id, Integration.kind == "github")
        )
    ).scalar_one_or_none()


async def access_for(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> GitHubAccess | None:
    row = await load_integration(db, user_id)
    if row is None or not row.enabled or not row.secret_encrypted:
        return None
    expires_at = row.config.get("expires_at")
    if expires_at and datetime.fromisoformat(expires_at) <= datetime.now(UTC):
        return None  # an expiring sign-in that was not renewed: GitHub would answer 401
    try:
        token = secret_box(settings).decrypt(row.secret_encrypted)
    except (EncryptionUnavailable, DecryptionFailed):
        return None
    return GitHubAccess(token=token, allowed_repos=list(row.config.get("allowed_repos") or []))


def _headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {token}",
        "User-Agent": "moloko",
    }


async def call(
    settings: Settings,
    token: str,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: Any = None,
    missing_ok: bool = False,  # 404 → None (e.g. "does this branch exist?")
) -> Any:
    try:
        async with httpx2.AsyncClient(
            base_url=API, transport=TRANSPORT, timeout=settings.integration_timeout_seconds
        ) as client:
            resp = await client.request(
                method, path, params=params, json=json, headers=_headers(token)
            )
    except httpx2.HTTPError:
        raise GitHubError("GitHub cannot be reached right now.") from None
    if resp.status_code == 404 and missing_ok:
        return None
    raise_for(resp)
    return resp.json() if resp.content else None


WHERE_PERMISSIONS = (
    "GitHub → Settings → Developer settings → Fine-grained tokens → this token → "
    "Repository permissions"
)


def _message(resp: httpx2.Response) -> str:
    """GitHub's own short explanation (safe: it never repeats the token)."""
    with contextlib.suppress(Exception):  # not JSON, or a streamed body not read
        return str(resp.json().get("message", ""))[:200]
    return ""


def _refused(resp: httpx2.Response) -> GitHubError:
    """A 403: rate limit, or what the token is missing — in words the owner can act on."""
    message = _message(resp)
    if resp.headers.get("x-ratelimit-remaining") == "0" or "rate limit" in message.lower():
        return GitHubError("GitHub rate limit reached. Try again later.")
    said = f" (GitHub: {message})" if message else ""
    request = resp.request
    if "workflow" in message.lower():
        return GitHubError(
            "GitHub refused: the token may not change GitHub Actions workflows "
            '(.github/workflows). Give it "Workflows: Read and write" in '
            f"{WHERE_PERMISSIONS}, or leave those files out.{said}"
        )
    if request.method == "GET":
        return GitHubError(f"The token is not allowed to read this (check its permissions).{said}")
    fine_grained = request.headers.get("authorization", "").startswith("Bearer github_pat_")
    if request.method == "POST" and CREATE_REPO_PATH.match(request.url.path):
        return GitHubError(
            "GitHub refused to create the repository. A sign-in through GitHub or a classic "
            'token needs the "repo" scope (and, in an organisation, the right to create '
            'repositories there); a fine-grained token needs "Administration: Read and write" '
            f"for that account or organisation.{said}"
        )
    if not fine_grained:  # a classic token: scopes, not permissions
        return GitHubError(
            "GitHub refused to write: the token may read but not change this repository. "
            'A classic token needs the "repo" scope; a fine-grained token needs '
            f'"Contents: Read and write" (and "Pull requests: Read and write").{said}'
        )
    for part, permission in (("/issues", "Issues"), ("/actions/", "Actions")):
        if part in request.url.path:
            return GitHubError(
                f'GitHub refused: give the fine-grained token "{permission}: Read and write" in '
                f"{WHERE_PERMISSIONS}, then try again.{said}"
            )
    if request.url.path.endswith("/pulls"):
        return GitHubError(
            "GitHub refused to open the pull request: the token may read this repository "
            'but not create pull requests. Give the fine-grained token "Pull requests: Read '
            f'and write" (and "Contents: Read and write" to push commits) in {WHERE_PERMISSIONS}, '
            f"then try again.{said}"
        )
    return GitHubError(
        "GitHub refused to write: the token can read this repository but may not change it. "
        'Give the fine-grained token "Contents: Read and write" (and "Pull requests: Read '
        f'and write" for pull requests) in {WHERE_PERMISSIONS}, then try again.{said}'
    )


def raise_for(resp: httpx2.Response) -> None:
    """A safe, user-facing GitHubError for an error answer (never the token or URL)."""
    if resp.status_code < 400:
        return
    if resp.status_code == 401:
        raise GitHubError("GitHub rejected the token. Check it in Integrations.")
    if resp.status_code == 403:
        raise _refused(resp)
    if resp.status_code == 404:
        raise GitHubError("Not found on GitHub (or the token cannot see it).")
    if resp.status_code == 409:
        raise GitHubError("GitHub reported a conflict (for example, the branch changed).")
    if resp.status_code == 422:
        message = _message(resp)
        with contextlib.suppress(Exception):  # e.g. "name already exists on this account"
            details = [str(e.get("message", "")) for e in resp.json().get("errors") or []]
            message = "; ".join(m for m in [message, *details] if m)[:300]
        raise GitHubError(f"GitHub refused the request: {message or 'validation failed'}.")
    message = _message(resp)  # e.g. 405 "Pull Request is not mergeable"
    raise GitHubError(
        f"GitHub answered HTTP {resp.status_code}" + (f": {message}." if message else ".")
    )


async def job_log_tail(
    settings: Settings, token: str, repo: str, job_id: int, max_chars: int
) -> tuple[str, bool]:
    """The end of a GitHub Actions job's log (at most ``max_chars``) and whether it was cut.

    Like ``download_archive``: GitHub redirects to a signed URL on its log storage; it is
    followed only to those hosts, without our token, and never logged or shown. The log is
    streamed and only its tail is kept."""
    try:
        async with httpx2.AsyncClient(
            base_url=API, transport=TRANSPORT, timeout=settings.integration_timeout_seconds
        ) as client:
            resp = await client.get(
                f"/repos/{repo}/actions/jobs/{job_id}/logs", headers=_headers(token)
            )
            raise_for(resp)
            parts = urlsplit(resp.headers.get("location", ""))
            host = parts.hostname or ""
            if resp.status_code not in (301, 302, 303, 307, 308) or not (
                parts.scheme == "https" and host.endswith(LOG_HOST_SUFFIXES)
            ):
                raise GitHubError("GitHub did not offer this job's log.")
            tail = b""
            cut = False
            keep = max_chars * 4  # bytes: UTF-8 is at most 4 per character
            async with client.stream(
                "GET", parts.geturl(), headers={"User-Agent": "moloko"}, follow_redirects=False
            ) as log:
                raise_for(log)
                if log.status_code != 200:
                    raise GitHubError(f"GitHub answered HTTP {log.status_code}.")
                async for chunk in log.aiter_bytes():
                    tail += chunk
                    if len(tail) > keep:
                        tail, cut = tail[-keep:], True
    except httpx2.HTTPError:
        raise GitHubError("GitHub cannot be reached right now.") from None
    text = tail.decode("utf-8", "replace")
    if len(text) > max_chars:
        text, cut = text[-max_chars:], True
    return text, cut


async def download_archive(
    settings: Settings, token: str, repo: str, ref: str, dest: Path, max_bytes: int
) -> None:
    """The repository at ``ref`` as a .tar.gz, streamed into ``dest`` (at most ``max_bytes``).

    GitHub answers with a redirect to codeload.github.com whose URL carries a short-lived
    token for private repositories. The redirect is followed only to that host, without our
    token, and the URL is never logged or shown."""
    try:
        async with httpx2.AsyncClient(
            base_url=API, transport=TRANSPORT, timeout=settings.integration_timeout_seconds
        ) as client:
            resp = await client.get(f"/repos/{repo}/tarball/{ref}", headers=_headers(token))
            raise_for(resp)
            location = resp.headers.get("location", "")
            parts = urlsplit(location)
            if resp.status_code not in (301, 302, 303, 307, 308) or not (
                parts.scheme == "https" and parts.hostname in ARCHIVE_HOSTS
            ):
                raise GitHubError("GitHub did not offer the repository archive.")
            async with client.stream(
                "GET", location, headers={"User-Agent": "moloko"}, follow_redirects=False
            ) as archive:
                raise_for(archive)
                if archive.status_code != 200:
                    raise GitHubError(f"GitHub answered HTTP {archive.status_code}.")
                size = 0
                with dest.open("wb") as fh:
                    async for chunk in archive.aiter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise GitHubError(
                                f"The repository archive is larger than {max_bytes} bytes "
                                "(GITHUB_CHECKOUT_MAX_BYTES)."
                            )
                        fh.write(chunk)
    except httpx2.HTTPError:
        raise GitHubError("GitHub cannot be reached right now.") from None


async def default_branch(settings: Settings, token: str, repo: str) -> str:
    data = await call(settings, token, "GET", f"/repos/{repo}")
    return str(data.get("default_branch") or "main")


def decode_content(item: dict[str, Any]) -> str:
    raw = base64.b64decode(item.get("content") or "")
    if b"\x00" in raw[:8192]:
        raise GitHubError("This looks like a binary file.")
    return raw.decode("utf-8", "replace")
