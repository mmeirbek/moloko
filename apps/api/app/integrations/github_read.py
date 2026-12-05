"""Reading GitHub with the owner's token: repositories, folders, files, issues, pull requests
with their CI checks, commits. One implementation for the agents' read tools
(``tools/builtin/github.py``) and the chat (``services/chat_github.py``). Runs on the server:
the token never leaves the backend. Raises ``GitHubError`` (safe to show) on failure."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings
from app.integrations import github as gh


async def list_repos(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    data = await gh.call(
        settings,
        access.token,
        "GET",
        "/user/repos",
        params={"per_page": args.get("limit", 50), "sort": "pushed"},
    )
    rows = [r for r in data if access.repo_allowed(r["full_name"])]
    lines = [
        f"{r['full_name']} ({'private' if r.get('private') else 'public'}, "
        f"default branch {r.get('default_branch')})"
        for r in rows
    ]
    return "\n".join(lines) or "No repositories."


async def list_dir(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    params = {"ref": args["ref"]} if args.get("ref") else None
    path = str(args.get("path", "")).strip("/")
    data = await gh.call(
        settings, access.token, "GET", f"/repos/{args['repo']}/contents/{path}", params=params
    )
    if isinstance(data, dict):
        return f"{data.get('path')} is a file ({data.get('size')} bytes)."
    return "\n".join(f"{i['path']}{'/' if i['type'] == 'dir' else ''}" for i in data) or "(empty)"


async def read_file(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    params = {"ref": args["ref"]} if args.get("ref") else None
    path = str(args["path"]).strip("/")
    data = await gh.call(
        settings, access.token, "GET", f"/repos/{args['repo']}/contents/{path}", params=params
    )
    if not isinstance(data, dict) or data.get("type") != "file":
        raise gh.GitHubError("Not a file.")
    if int(data.get("size") or 0) > settings.workspace_max_file_bytes:
        raise gh.GitHubError("The file is too large to read.")
    return gh.decode_content(data)


async def list_issues(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    data = await gh.call(
        settings,
        access.token,
        "GET",
        f"/repos/{args['repo']}/issues",
        params={"state": args.get("state", "open"), "per_page": args.get("limit", 30)},
    )
    lines = [
        f"#{i['number']} [{i['state']}] {i['title']}"
        + (" (pull request)" if "pull_request" in i else "")
        for i in data
    ]
    return "\n".join(lines) or "No issues."


async def get_issue(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    repo, number = args["repo"], args["number"]
    issue = await gh.call(settings, access.token, "GET", f"/repos/{repo}/issues/{number}")
    comments = await gh.call(
        settings,
        access.token,
        "GET",
        f"/repos/{repo}/issues/{number}/comments",
        params={"per_page": 20},
    )
    parts = [
        f"#{issue['number']} {issue['title']} [{issue['state']}] by {issue['user']['login']}",
        issue.get("body") or "",
    ]
    parts += [f"--- {c['user']['login']}:\n{c.get('body') or ''}" for c in comments]
    return "\n\n".join(parts)


async def list_commits(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    params: dict[str, Any] = {"per_page": args.get("limit", 20)}
    if args.get("ref"):
        params["sha"] = args["ref"]
    if args.get("path"):
        params["path"] = args["path"]
    data = await gh.call(
        settings, access.token, "GET", f"/repos/{args['repo']}/commits", params=params
    )
    lines = [
        f"{c['sha'][:10]} {c['commit']['author']['date'][:10]} "
        f"{c['commit']['message'].splitlines()[0][:120]}"
        for c in data
    ]
    return "\n".join(lines) or "No commits."


async def list_pulls(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    data = await gh.call(
        settings,
        access.token,
        "GET",
        f"/repos/{args['repo']}/pulls",
        params={"state": args.get("state", "open"), "per_page": args.get("limit", 30)},
    )
    lines = [
        f"#{p['number']} [{p['state']}{', draft' if p.get('draft') else ''}] {p['title']} "
        f"({p['head']['ref']} → {p['base']['ref']}, by {p['user']['login']})"
        for p in data
    ]
    return "\n".join(lines) or "No pull requests."


async def get_pull(settings: Settings, access: gh.GitHubAccess, args: dict[str, Any]) -> str:
    """One pull request: its state, branches, changed files and the CI checks of its head."""
    repo, number = args["repo"], args["number"]
    pull = await gh.call(settings, access.token, "GET", f"/repos/{repo}/pulls/{number}")
    sha = pull["head"]["sha"]
    checks = await gh.call(
        settings,
        access.token,
        "GET",
        f"/repos/{repo}/commits/{sha}/check-runs",
        params={"per_page": 50},
    )
    state = "merged" if pull.get("merged") else pull["state"]
    parts = [
        f"#{pull['number']} {pull['title']} [{state}{', draft' if pull.get('draft') else ''}] "
        f"by {pull['user']['login']}",
        f"{pull['head']['ref']} → {pull['base']['ref']}; {pull.get('changed_files', 0)} files, "
        f"+{pull.get('additions', 0)} -{pull.get('deletions', 0)}; "
        f"mergeable: {pull.get('mergeable_state') or 'unknown'}",
        pull.get("body") or "",
    ]
    runs = (checks or {}).get("check_runs") or []
    if runs:
        parts.append(
            "CI checks:\n"
            + "\n".join(
                f"- {r['name']}: {r.get('conclusion') or r.get('status') or 'unknown'}"
                for r in runs
            )
        )
    else:
        parts.append("CI checks: none reported.")
    return "\n\n".join(p for p in parts if p)


READS = {
    "github_list_repos": list_repos,
    "github_list_dir": list_dir,
    "github_read_file": read_file,
    "github_list_issues": list_issues,
    "github_get_issue": get_issue,
    "github_list_commits": list_commits,
    "github_list_pulls": list_pulls,
    "github_get_pull": get_pull,
}
