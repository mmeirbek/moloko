"""``github_api``: any GitHub REST API call the dedicated tools do not cover (owner's decision,
2026-12-16). Only api.github.com (``integrations/github.py`` pins the host; the path must be a
plain absolute path). GET is ``read``; every other method is ``sensitive`` — the owner
approves the exact request, and no «больше не спрашивать» is offered for it (there is no
repository to scope it to). Paths under ``/repos/{owner}/{repo}`` obey the allowed
repositories; with a non-empty allow-list the paths that reach repositories another way
(by id, search) are refused."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import unquote

from app.integrations import github as gh
from app.tools.base import (
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
)
from app.tools.builtin.github import GitHubTool, _access

_SEGMENT = re.compile(r"^[A-Za-z0-9._~@:+,=%!$'()*-]+$")
MAX_BODY_CHARS = 100_000
BY_OTHER_WAY = ("repositories", "search")  # reach repositories outside /repos/{owner}/{repo}


def parse_path(path: str) -> tuple[list[str], str | None]:
    """The path's segments and the ``owner/name`` it is about (``/repos/...``), or a
    ScopeError: only plain absolute paths on the API host, no ``..``, no encoded slashes."""
    if not path.startswith("/") or path.startswith("//"):
        raise ScopeError("path must start with a single / (no URL, no host)")
    raw = path[1:].rstrip("/").split("/") if path != "/" else []
    if any(not s or not _SEGMENT.match(s) for s in raw):
        raise ScopeError("path has an empty or invalid segment (no ?, #, \\ or spaces)")
    segments = [unquote(s) for s in raw]
    for seg in segments:
        if seg in (".", "..") or "/" in seg or "\\" in seg or "%" in seg:
            raise ScopeError("path may not contain . or .. segments or encoded / \\ %")
    repo = None
    if segments and segments[0] == "repos":
        if len(segments) < 3:
            raise ScopeError("a /repos path needs /repos/{owner}/{repo}")
        repo = f"{segments[1]}/{segments[2]}"
        if not gh.REPO_RE.match(repo):
            raise ScopeError("repository must be owner/name")
    return segments, repo


class GitHubApi(GitHubTool):
    name = "github_api"
    title = "GitHub API"
    description = (
        "Call any GitHub REST API endpoint on api.github.com when no other github_ tool does "
        "the job (labels, milestones, releases, workflow dispatch, …). path is the API path "
        "(e.g. /repos/OWNER/REPO/labels), query the URL parameters, body the JSON body. GET "
        "runs at once; POST, PUT, PATCH and DELETE need the owner's approval (unless the owner "
        "gave this agent full access)."
    )
    category = ToolCategory.SENSITIVE  # narrowed to read for GET (category_for)
    input_schema = object_schema(
        {
            "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
            "path": {"type": "string", "minLength": 1, "maxLength": 1000},
            "query": {
                "type": "object",
                "maxProperties": 30,
                "additionalProperties": {"type": ["string", "integer", "number", "boolean"]},
            },
            "body": {"type": ["object", "array"]},
        },
        ["method", "path"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        segments, repo = parse_path(args["path"])
        if "body" in args and args["method"] == "GET":
            raise ScopeError("a GET request has no body")
        if len(json.dumps(args.get("body"))) > MAX_BODY_CHARS:
            raise ScopeError(f"body is larger than {MAX_BODY_CHARS} characters")
        access = await _access(ctx)
        if repo is not None and not access.repo_allowed(repo):
            raise ScopeError(f"{repo} is not in the allowed repositories")
        if access.allowed_repos and segments and segments[0] in BY_OTHER_WAY:
            raise ScopeError(
                f"/{segments[0]} can reach repositories outside the allowed ones; use "
                "/repos/{owner}/{repo} paths"
            )

    async def category_for(self, ctx: ToolContext, args: dict[str, Any]) -> ToolCategory:
        return ToolCategory.READ if args["method"] == "GET" else ToolCategory.SENSITIVE

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        _, repo = parse_path(args["path"])
        query = "&".join(f"{k}={v}" for k, v in (args.get("query") or {}).items())
        target = args["path"] + (f"?{query}" if query else "")
        body = json.dumps(args["body"], ensure_ascii=False) if "body" in args else ""
        return OperationInfo(
            summary=f"GitHub API: {args['method']} {target}"[:500],
            resources=[f"github:{repo}"] if repo else ["github:api.github.com"],
            consequences=(
                "moloko sends this request to api.github.com with your GitHub sign-in; it can "
                "create, change or delete things on GitHub."
                + (f" Body: {body[:1200]}{'…' if len(body) > 1200 else ''}" if body else "")
            ),
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        access = await _access(ctx)
        try:
            data = await gh.call(
                ctx.settings,
                access.token,
                args["method"],
                args["path"],
                params=args.get("query"),
                json=args.get("body"),
            )
        except gh.GitHubError as exc:
            raise ToolFailed(str(exc)) from None
        except ValueError:  # not JSON (a diff, a redirect to a download)
            raise ToolFailed("GitHub answered with something that is not JSON.") from None
        if data is None:
            return ToolOutput(f"{args['method']} {args['path']}: done (no content).")
        text = json.dumps(data, ensure_ascii=False, indent=1)
        limit = ctx.settings.tool_output_max_chars
        if len(text) > limit:
            text = text[:limit] + f"\n… (answer cut at {limit} characters; use query to narrow it)"
        return ToolOutput(text)


API_TOOLS = (GitHubApi(),)
