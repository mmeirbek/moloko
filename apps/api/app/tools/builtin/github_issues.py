"""GitHub issues and comments (owner's decision, 2026-12-16): creating and updating issues
and commenting on issues and pull requests are ``write`` — they run without the owner's
approval at the balanced level and are audited like every tool call."""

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
from app.tools.builtin.github import NUMBER, REPO, GitHubTool, _call

TITLE = string_prop("Title", minLength=1, maxLength=256)
BODY = {"type": "string", "maxLength": 60000, "description": "Text (Markdown)"}
LOGIN = {"type": "string", "pattern": r"^[A-Za-z0-9-]{1,39}$"}
LABELS = {
    "type": "array",
    "items": {"type": "string", "minLength": 1, "maxLength": 100},
    "maxItems": 50,
    "description": "Labels (replaces the current ones when updating)",
}
ASSIGNEES = {
    "type": "array",
    "items": LOGIN,
    "maxItems": 10,
    "description": "GitHub logins (replaces the current ones when updating)",
}


class CreateIssue(GitHubTool):
    name = "github_create_issue"
    title = "Create a GitHub issue"
    description = "Open a new issue in a repository, optionally with labels and assignees."
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {"repo": REPO, "title": TITLE, "body": BODY, "labels": LABELS, "assignees": ASSIGNEES},
        ["repo", "title"],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Create issue in {args['repo']}: {args['title'][:120]}",
            resources=[f"github:{args['repo']}"],
            consequences="A new issue is published under your GitHub account; people "
            "watching the repository are notified.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body = {k: args[k] for k in ("title", "body", "labels", "assignees") if k in args}
        data = await _call(ctx, "POST", f"/repos/{args['repo']}/issues", json=body)
        return ToolOutput(f"Created issue #{data['number']}: {data['html_url']}")


class UpdateIssue(GitHubTool):
    name = "github_update_issue"
    title = "Update a GitHub issue"
    description = (
        "Change an issue (or a pull request's labels and assignees): title, body, state "
        "(open / closed), labels, assignees. Only the fields given change."
    )
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "repo": REPO,
            "number": NUMBER,
            "title": TITLE,
            "body": BODY,
            "state": {"type": "string", "enum": ["open", "closed"]},
            "state_reason": {
                "type": "string",
                "enum": ["completed", "not_planned", "reopened"],
            },
            "labels": LABELS,
            "assignees": ASSIGNEES,
        },
        ["repo", "number"],
    )
    FIELDS = ("title", "body", "state", "state_reason", "labels", "assignees")

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if not any(k in args for k in self.FIELDS):
            raise ScopeError("nothing to change")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        changed = ", ".join(k for k in self.FIELDS if k in args)
        state = f" → {args['state']}" if "state" in args else ""
        return OperationInfo(
            summary=f"Update #{args['number']} in {args['repo']} ({changed}){state}",
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences="The issue changes on GitHub; its watchers may be notified.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        body = {k: args[k] for k in self.FIELDS if k in args}
        data = await _call(
            ctx, "PATCH", f"/repos/{args['repo']}/issues/{args['number']}", json=body
        )
        return ToolOutput(f"Updated #{data['number']} [{data['state']}]: {data['html_url']}")


class AddComment(GitHubTool):
    name = "github_add_comment"
    title = "Comment on GitHub"
    description = "Add a comment to an issue or a pull request (its conversation tab)."
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {"repo": REPO, "number": NUMBER, "body": {**BODY, "minLength": 1}},
        ["repo", "number", "body"],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Comment on #{args['number']} in {args['repo']}: {args['body'][:120]}",
            resources=[f"github:{args['repo']}#{args['number']}"],
            consequences="A comment is published under your GitHub account; participants "
            "are notified.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        data = await _call(
            ctx,
            "POST",
            f"/repos/{args['repo']}/issues/{args['number']}/comments",
            json={"body": args["body"]},
        )
        return ToolOutput(f"Commented on #{args['number']}: {(data or {}).get('html_url', '')}")


ISSUE_TOOLS = (CreateIssue(), UpdateIssue(), AddComment())
