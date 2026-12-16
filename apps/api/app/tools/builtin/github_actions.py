"""GitHub Actions / CI (owner's decision, 2026-12-16): reading runs, checks and a job's log is
``read``; re-running a workflow run (or only its failed jobs) is ``write`` (no approval at the
balanced level, audited)."""

from __future__ import annotations

from typing import Any

from app.integrations import github as gh
from app.tools.base import (
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.tools.builtin.github import LIMIT, NUMBER, REPO, GitHubTool, _access, _call
from app.tools.builtin.github_pulls import SHA

ID = {"type": "integer", "minimum": 1}
REF = string_prop("Branch, tag or commit SHA", maxLength=200)


class _RefTool(GitHubTool):
    """Takes a branch (``branch``), a commit (``sha``/``ref``) or a pull request (``pr``)."""

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if args.get("ref") and not gh.BRANCH_RE.match(args["ref"]):
            raise ScopeError(f"invalid branch, tag or commit: {args['ref']}")

    async def _head_sha(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        pull = await _call(ctx, "GET", f"/repos/{args['repo']}/pulls/{args['pr']}")
        return str(pull["head"]["sha"])


class ListWorkflowRuns(_RefTool):
    name = "github_list_workflow_runs"
    title = "List CI runs"
    description = (
        "List GitHub Actions workflow runs of a repository, newest first; filter by branch, "
        "commit (sha) or pull request (pr = its head commit). Gives run ids for "
        "github_rerun_workflow."
    )
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "repo": REPO,
            "branch": string_prop("Branch", maxLength=200),
            "sha": SHA,
            "pr": NUMBER,
            "status": {
                "type": "string",
                "enum": ["queued", "in_progress", "completed", "success", "failure"],
            },
            "limit": LIMIT,
        },
        ["repo"],
    )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        params: dict[str, Any] = {"per_page": args.get("limit", 20)}
        if args.get("branch"):
            params["branch"] = args["branch"]
        if args.get("status"):
            params["status"] = args["status"]
        sha = await self._head_sha(ctx, args) if args.get("pr") else args.get("sha")
        if sha:
            params["head_sha"] = sha
        data = await _call(ctx, "GET", f"/repos/{args['repo']}/actions/runs", params=params)
        lines = [
            f"run {r['id']} {r.get('name') or ''} [{r.get('conclusion') or r.get('status')}] "
            f"{r.get('head_branch')} {str(r.get('head_sha', ''))[:10]} {r.get('event')} "
            f"{str(r.get('created_at', ''))[:16]} {r.get('html_url', '')}"
            for r in (data or {}).get("workflow_runs") or []
        ]
        return ToolOutput("\n".join(lines) or "No workflow runs.")


class GetChecks(_RefTool):
    name = "github_get_checks"
    title = "CI checks of a commit"
    description = (
        "The CI checks and commit statuses of a branch, commit (ref) or pull request (pr). "
        "A GitHub Actions check's job id opens its log with github_job_log."
    )
    category = ToolCategory.READ
    input_schema = object_schema({"repo": REPO, "ref": REF, "pr": NUMBER}, ["repo"])

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        await super().check_scope(ctx, args)
        if not args.get("ref") and not args.get("pr"):
            raise ScopeError("give ref or pr")

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        repo = args["repo"]
        ref = await self._head_sha(ctx, args) if args.get("pr") else args["ref"]
        checks = await _call(
            ctx, "GET", f"/repos/{repo}/commits/{ref}/check-runs", params={"per_page": 100}
        )
        status = await _call(ctx, "GET", f"/repos/{repo}/commits/{ref}/status")
        lines = [f"Checks of {ref}:"]
        for r in (checks or {}).get("check_runs") or []:
            app = (r.get("app") or {}).get("slug")
            job = f" (job id {r['id']})" if app == "github-actions" else ""
            lines.append(f"- {r['name']}: {r.get('conclusion') or r.get('status')}{job}")
        for s in (status or {}).get("statuses") or []:
            lines.append(f"- {s.get('context')}: {s.get('state')} {s.get('description') or ''}")
        if len(lines) == 1:
            lines.append("none reported.")
        else:
            lines.append(f"Combined status: {(status or {}).get('state', 'unknown')}")
        return ToolOutput("\n".join(lines))


class JobLog(GitHubTool):
    name = "github_job_log"
    title = "CI job log"
    description = (
        "The end of a GitHub Actions job's log (job id from github_get_checks), to see why "
        "it failed."
    )
    category = ToolCategory.READ
    input_schema = object_schema({"repo": REPO, "job_id": ID}, ["repo", "job_id"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        access = await _access(ctx)
        keep = max(200, ctx.settings.tool_output_max_chars - 200)  # inside the runner's cut
        try:
            text, cut = await gh.job_log_tail(
                ctx.settings, access.token, args["repo"], args["job_id"], keep
            )
        except gh.GitHubError as exc:
            raise ToolFailed(str(exc)) from None
        head = f"Log of job {args['job_id']}" + (f" (last {len(text)} characters)" if cut else "")
        return ToolOutput(f"{head}:\n{text}")


class RerunWorkflow(GitHubTool):
    name = "github_rerun_workflow"
    title = "Re-run CI"
    description = "Re-run a GitHub Actions workflow run (run id), or only its failed jobs."
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {"repo": REPO, "run_id": ID, "failed_only": {"type": "boolean"}}, ["repo", "run_id"]
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        what = "the failed jobs of" if args.get("failed_only") else ""
        return OperationInfo(
            summary=f"Re-run {what} workflow run {args['run_id']} in {args['repo']}".replace(
                "  ", " "
            ),
            resources=[f"github:{args['repo']}"],
            consequences="GitHub Actions runs these jobs again (it uses Actions minutes; a "
            "deploy job in the run runs again too).",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        tail = "rerun-failed-jobs" if args.get("failed_only") else "rerun"
        await _call(ctx, "POST", f"/repos/{args['repo']}/actions/runs/{args['run_id']}/{tail}")
        which = "Its failed jobs are" if args.get("failed_only") else "It is"
        return ToolOutput(f"Re-ran workflow run {args['run_id']}. {which} queued again.")


ACTIONS_TOOLS = (ListWorkflowRuns(), GetChecks(), JobLog(), RerunWorkflow())
