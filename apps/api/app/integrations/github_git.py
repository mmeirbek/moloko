"""git's smart HTTP protocol, the small part moloko's git proxy needs (``api/v1/agent_git.py``):
the commands at the head of a ``git-receive-pack`` request, a refusal git shows as
``! [remote rejected] … (reason)``, and the upstream call to github.com with the owner's token.

github.com is pinned here (an environment variable cannot redirect the token); the token goes
only into the upstream request's ``Authorization`` header and is never logged or answered."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field

import httpx2

from app.core.config import Settings

HOST = "https://github.com"
SERVICES = ("git-upload-pack", "git-receive-pack")
ZERO = "0" * 40
COMMANDS_MAX_BYTES = 1_000_000  # the command list of one push (the pack data follows it)
_SHA = re.compile(r"^[0-9a-f]{40}$")
# What goes upstream from git's request, and back from GitHub's answer.
REQUEST_HEADERS = ("content-type", "content-encoding", "accept", "git-protocol")
RESPONSE_HEADERS = ("content-type", "cache-control", "expires", "pragma")

TRANSPORT: httpx2.AsyncBaseTransport | None = None  # tests


class ProtocolError(ValueError):
    """A request that is not a git push moloko understands (safe to show)."""


@dataclass(frozen=True)
class Command:
    old: str
    new: str
    ref: str


@dataclass
class Commands:
    commands: list[Command] = field(default_factory=list)
    capabilities: set[str] = field(default_factory=set)
    end: int = 0  # where the pack data starts


def pkt(data: bytes) -> bytes:
    return f"{len(data) + 4:04x}".encode() + data


def read_commands(body: bytes) -> Commands | None:
    """The ref updates at the head of a receive-pack request; None while ``body`` does not
    hold all of them yet. ProtocolError for anything else (a signed push, garbage)."""
    found = Commands()
    pos = 0
    while True:
        if len(body) < pos + 4:
            return None
        try:
            size = int(body[pos : pos + 4], 16)
        except ValueError:
            raise ProtocolError("not a git request") from None
        if size == 0:
            found.end = pos + 4
            return found
        if size < 5:
            raise ProtocolError("not a git request")
        if len(body) < pos + size:
            return None
        line = body[pos + 4 : pos + size].rstrip(b"\n")
        pos += size
        if b"\0" in line:
            line, caps = line.split(b"\0", 1)
            found.capabilities |= set(caps.decode("ascii", "replace").split())
        text = line.decode("utf-8", "replace")
        if text.startswith("shallow "):
            continue
        if text.startswith("push-cert"):
            raise ProtocolError("signed pushes are not supported here")
        parts = text.split(" ", 2)
        if len(parts) != 3 or not _SHA.match(parts[0]) or not _SHA.match(parts[1]):
            raise ProtocolError("not a git push")
        found.commands.append(Command(*parts))


def refusal(found: Commands, reason: str) -> bytes:
    """A receive-pack answer that refuses every ref with ``reason`` (one line), the way a
    server-side hook does: git prints ``! [remote rejected] branch -> branch (reason)`` and
    ``remote: moloko: reason``, and exits with an error."""
    reason = " ".join(reason.split())[:600]
    status = pkt(b"unpack ok\n")
    for command in found.commands:
        status += pkt(f"ng {command.ref} {reason}\n".encode())
    status += b"0000"
    caps = found.capabilities
    if "side-band-64k" not in caps and "side-band" not in caps:
        return status
    limit = 65515 if "side-band-64k" in caps else 995
    out = pkt(b"\x02" + f"moloko: {reason}\n".encode())
    for i in range(0, len(status), limit):
        out += pkt(b"\x01" + status[i : i + limit])
    return out + b"0000"


def pushed(answer: bytes) -> bool:
    """Did GitHub take every ref of the push (its report-status, side-band or not)?"""
    return b"unpack ok" in answer and b"ng refs/" not in answer


def client(settings: Settings) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=HOST,
        transport=TRANSPORT,
        timeout=httpx2.Timeout(settings.github_transfer_timeout_seconds, connect=15),
        follow_redirects=False,
    )


def upstream_headers(token: str | None, incoming: dict[str, str]) -> dict[str, str]:
    """git's own headers that matter, and the token (None: anonymous, public repositories)."""
    headers = {k: v for k, v in incoming.items() if k.lower() in REQUEST_HEADERS}
    if token is not None:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        headers["Authorization"] = f"Basic {basic}"
    headers["User-Agent"] = "git/moloko"
    return headers


def upstream_refusal(status: int) -> str | None:
    """What to tell the agent when github.com refuses (never GitHub's raw answer)."""
    if status == 401:
        return (
            "GitHub rejected moloko's GitHub sign-in: the owner should sign in again in "
            "Настройки → Интеграции → GitHub"
        )
    if status == 403:
        return "GitHub refused this for moloko's GitHub sign-in (permissions or rate limit)"
    if status == 404:
        return "not found on GitHub (or moloko's GitHub sign-in cannot see it)"
    return None
