"""Working on GitHub pull requests (owner's decision, 2026-12-16): reading their files and
review comments is ``read``; reviewing, commenting, requesting reviewers and changing the
title, body or state are ``write`` (no approval at the balanced level, audited). Merging lands
the changes on the target branch and may start deploys: ``sensitive``, the owner approves it."""

from __future__ import annotations

from typing import Any

from app.tools.base import (
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.tools.builtin.github import LIMIT, NUMBER, REPO, GitHubTool, _call
from app.tools.builtin.github_issues import BODY, LOGIN, TITLE

SHA = string_prop("Commit SHA", pattern=r"^[0-9a-fA-F]{7,40}$")
PATCH_CHARS = 3000  # per file: the whole answer is cut by TOOL_OUTPUT_MAX_CHARS anyway


def _pull(args: dict[str, Any]) -> str:
    return f"/repos/{args['repo']}/pulls/{args['number']}"


class ListPullFiles(GitHubTool):
    name = "github_list_pull_files"
    title = "Pull request files"
    description = (
        "List the files a pull request changes, with their diff (patch) unless patch is false."
    )
    category = ToolCategory.READ
    input_schema = object_schema(
        {"repo": REPO, "number": NUMBER, "patch": {"type": "boolean"}, "limit": LIMIT},
        ["repo", "number"],
    )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        files = await _call(
            ctx, "GET", f"{_pull(args)}/files", params={"per_page": args.get("limit", 100)}
        )
        parts = []
        for f in files:
            line = (
                f"{f['status']} {f['filename']} (+{f.get('additions', 0)} -{f.get('deletions', 0)})"
            )
            patch = f.get("patch")
            if args.get("patch", True) and patch:
                cut = len(patch) > PATCH_CHARS
                line += "\n" + patch[:PATCH_CHARS] + ("\n… (patch cut)" if cut else "")
            parts.append(line)
        return ToolOutput("\n\n".join(parts) or "No changed files.")


class ListPullComments(GitHubTool):
    name = "github_list_pull_comments"
    title = "Pull request reviews"
    description = (
        "Read a pull request's reviews and its inline review comments (the conversation "
        "comments are in github_get_issue)."
    )
    category = ToolCategory.READ
    input_schema = object_schema(
        {"repo": REPO, "number": NUMBER, "limit": LIMIT}, ["repo", "number"]
    )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        params = {"per_page": args.get("limit", 50)}
        reviews = await _call(ctx, "GET", f"{_pull(args)}/reviews", params=params)
        comments = await _call(ctx, "GET", f"{_pull(args)}/comments", params=params)
        parts = [
            f"Review by {r['user']['login']}: {r['state']}"
            + (f"\n{r['body']}" if r.get("body") else "")
            for r in reviews
        ]
        parts += [
            f"{c['path']}:{c.get('line') or c.get('original_line') or '?'} "
            f"{c['user']['login']} (comment {c['id']}):\n{c.get('body') or ''}"
            for c in comments
        ]
        return ToolOutput("\n\n".join(parts) or "No reviews or review comments.")


class ReviewPull(GitHubTool):
    name = "github_review_pull"
    title = "Review a pull request"
    description = (
        "Submit a review: COMMENT, APPROVE or REQUEST_CHANGES, with a text (needed except for "
        "APPROVE) and optional inline comments on lines of the new version."
    )
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "repo": REPO,
            "number": NUMBER,
            "event": {"type": "string", "enum": ["COMMENT", "APPROVE", "REQUEST_CHANGES"]},
            "body": BODY,
            "comments": {
                "type": "array",
                "maxItems": 50,
                "items": object_schema(
                    {
                        "path": string_prop("File path", minLength=1, maxLength=512),
                        "line": {"type": "integer", "minimum": 1},
                        "body": {**BODY, "minLength": 1},
                    },
                    ["path", "line", "body"],
                ),
            },
        },
        ["repo", "number", "event"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if args["event"] != "APPROVE" and not str(args.get("body", "")).strip():
            raise ScopeError(f"a {args['event']} review needs a body")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Review #{args['number']} in {args['repo']}: {args['event']} "
            f"{str(args.get('body', ''))[:120]}",
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences="A review is published under your GitHub account.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body: dict[str, Any] = {"event": args["event"]}
        if args.get("body"):
            body["body"] = args["body"]
        if args.get("comments"):
            body["comments"] = [{**c, "side": "RIGHT"} for c in args["comments"]]
        data = await _call(ctx, "POST", f"{_pull(args)}/reviews", json=body)
        return ToolOutput(
            f"Submitted a {data.get('state', args['event'])} review: {data.get('html_url', '')}"
        )


class UpdatePull(GitHubTool):
    name = "github_update_pull"
    title = "Update a pull request"
    description = "Change a pull request's title or body, or close / reopen it (state)."
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "repo": REPO,
            "number": NUMBER,
            "title": TITLE,
            "body": BODY,
            "state": {"type": "string", "enum": ["open", "closed"]},
        },
        ["repo", "number"],
    )
    FIELDS = ("title", "body", "state")

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if not any(k in args for k in self.FIELDS):
            raise ScopeError("nothing to change")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        changed = ", ".join(k for k in self.FIELDS if k in args)
        state = f" → {args['state']}" if "state" in args else ""
        return OperationInfo(
            summary=f"Update pull request #{args['number']} in {args['repo']} ({changed}){state}",
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences="The pull request changes on GitHub; its watchers may be notified.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body = {k: args[k] for k in self.FIELDS if k in args}
        data = await _call(ctx, "PATCH", _pull(args), json=body)
        return ToolOutput(
            f"Updated pull request #{data['number']} [{data['state']}]: {data['html_url']}"
        )


class RequestReviewers(GitHubTool):
    name = "github_request_reviewers"
    title = "Request reviewers"
    description = "Ask people (GitHub logins) or teams (slugs) to review a pull request."
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "repo": REPO,
            "number": NUMBER,
            "reviewers": {"type": "array", "items": LOGIN, "maxItems": 15},
            "team_reviewers": {
                "type": "array",
                "items": {"type": "string", "pattern": r"^[A-Za-z0-9_.-]{1,100}$"},
                "maxItems": 15,
            },
        },
        ["repo", "number"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if not args.get("reviewers") and not args.get("team_reviewers"):
            raise ScopeError("give reviewers or team_reviewers")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        who = ", ".join([*args.get("reviewers", []), *args.get("team_reviewers", [])])
        return OperationInfo(
            summary=f"Request review of #{args['number']} in {args['repo']} from {who}"[:500],
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences="The reviewers are notified by GitHub.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body = {k: args[k] for k in ("reviewers", "team_reviewers") if args.get(k)}
        await _call(ctx, "POST", f"{_pull(args)}/requested_reviewers", json=body)
        who = ", ".join([*args.get("reviewers", []), *args.get("team_reviewers", [])])
        return ToolOutput(f"Requested a review of #{args['number']} from {who}.")


class MergePull(GitHubTool):
    name = "github_merge_pull"
    title = "Merge a pull request"
    description = (
        "Merge a pull request into its target branch (method merge, squash or rebase; "
        "expected_head_sha refuses the merge if the branch moved). Needs the owner's "
        "approval (unless the owner gave this agent full access)."
    )
    category = ToolCategory.SENSITIVE
    input_schema = object_schema(
        {
            "repo": REPO,
            "number": NUMBER,
            "method": {"type": "string", "enum": ["merge", "squash", "rebase"]},
            "expected_head_sha": SHA,
            "commit_title": string_prop("Merge commit title", maxLength=256),
            "commit_message": {"type": "string", "maxLength": 20000},
        },
        ["repo", "number"],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        method = args.get("method", "merge")
        sha = f" (head {args['expected_head_sha'][:10]})" if args.get("expected_head_sha") else ""
        return OperationInfo(
            summary=f"Merge pull request #{args['number']} in {args['repo']} ({method}){sha}",
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences=(
                "The pull request's changes land on its target branch (often the default "
                "branch). That may start deploys or releases set up on that branch."
            ),
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body: dict[str, Any] = {"merge_method": args.get("method", "merge")}
        if args.get("expected_head_sha"):
            body["sha"] = args["expected_head_sha"]
        for key in ("commit_title", "commit_message"):
            if args.get(key):
                body[key] = args[key]
        data = await _call(ctx, "PUT", f"{_pull(args)}/merge", json=body)
        if not data or not data.get("merged"):
            message = (data or {}).get("message") or "GitHub did not merge it."
            return ToolOutput(f"Not merged: {message}", is_error=True)
        return ToolOutput(f"Merged #{args['number']} as {str(data.get('sha', ''))[:10]}.")


PULL_TOOLS = (
    ListPullFiles(),
    ListPullComments(),
    ReviewPull(),
    UpdatePull(),
    RequestReviewers(),
    MergePull(),
)
