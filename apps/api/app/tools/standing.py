"""Standing approvals («Одобрить и больше не спрашивать», the owner's decision — see
docs/decisions.md): when the owner approves an action and asks not to be asked again, the
agent may do that kind of action from then on without an approval.

What "that kind" is depends on the tool:

* ``terminal_run`` — the programs the command runs (``pytest``, ``npm``, ``git``…). A later
  command is covered only if EVERY program in it is allowed; command substitution
  (``$(…)``, backticks) and anything that cannot be parsed always ask again. Shells,
  interpreters and wrappers (``bash``, ``python3``, ``node``, ``env``, ``xargs``…) and the
  publish/sign-in subcommands of package tools (``npm publish``…) are never covered: they
  would allow anything. With package
  downloads (``network: "packages"``) the scope is ``packages:<program>``: it also covers
  that program without network, but an offline approval never covers downloads;
* GitHub tools — the repository; ``browser_screenshot`` — the site; ``agent_ask`` /
  ``agent_tell`` — the colleague;
* everything else — the tool itself (e.g. writing files in the agent's own workspace).

Stored on the agent (``agents.permissions["always"]``), never copied to templates or other
agents; the owner removes them on the agent's page. They only turn "needs approval" into
"allowed": "denied" stays denied, and the owner's "approve every use" override still asks.
"""

from __future__ import annotations

import re
import shlex
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from app.models.agent import Agent

MAX_RULES = 200
# terminal_run with network "packages": its scopes are "packages:<program>" (":" never
# occurs in a program name), so allowing `npm` offline does not allow downloads.
PACKAGES = "packages:"
_PROGRAM = re.compile(r"^[A-Za-z0-9_.+-]{1,64}$")
_OPERATOR = re.compile(r"^[;&|\n]+$")


# Programs that run whatever code or command their arguments say: allowing one would allow
# everything, so a command with one of these is never offered "don't ask again".
_RUNS_ANYTHING = frozenset(
    {
        *("sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "csh", "tcsh", "ash", "busybox"),
        *("node", "nodejs", "deno", "bun", "bunx", "npx", "pnpx", "uvx", "pipx", "tsx", "ts-node"),
        *("perl", "ruby", "irb", "php", "lua", "luajit", "tclsh", "wish", "Rscript", "julia"),
        *("awk", "gawk", "mawk", "nawk", "osascript", "pwsh", "powershell"),
        *("env", "xargs", "parallel", "sudo", "doas", "su", "nohup", "setsid", "timeout"),
        *("nice", "ionice", "time", "watch", "stdbuf", "strace", "chroot", "unshare", "script"),
        *("exec", "eval", "source", ".", "command", "builtin", "trap"),
    }
)
_INTERPRETER = re.compile(r"^(python|pypy|jython|ipython)[0-9.]*$")
# Subcommands of package tools that publish, sign in or run arbitrary code: never "always".
_RISKY_SUBCOMMANDS: dict[str, frozenset[str]] = {
    **dict.fromkeys(
        ("npm", "pnpm", "yarn"),
        frozenset(
            {
                *("publish", "unpublish", "deprecate", "dist-tag", "login", "logout"),
                *("adduser", "add-user", "token", "owner", "access", "team", "org", "profile"),
                *("exec", "x", "dlx", "npm"),
            }
        ),
    ),
    "uv": frozenset({"publish", "run", "tool"}),
    "poetry": frozenset({"publish", "run", "config", "shell"}),
    "pip": frozenset({"config"}),
    "pip3": frozenset({"config"}),
    "cargo": frozenset({"publish", "login", "logout", "owner", "yank", "run", "install"}),
    "gem": frozenset({"push", "signin", "signout", "owner", "yank"}),
    "twine": frozenset({"upload", "register"}),
    "gh": frozenset({"auth", "api", "secret", "release", "repo", "extension"}),
    "docker": frozenset({"login", "push", "run", "exec"}),
    "git": frozenset({"push", "config", "credential", "submodule", "-c"}),
    "find": frozenset({"-exec", "-execdir", "-ok", "-okdir", "-delete"}),
}


def _commands(command: str) -> list[list[str]] | None:
    """The simple commands of a shell command line, as words; None when that cannot be
    said safely."""
    if "$(" in command or "`" in command:
        return None
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:  # unbalanced quotes
        return None
    found: list[list[str]] = []
    for token in tokens:
        if _OPERATOR.match(token):
            if found and found[-1]:
                found.append([])
            continue
        if not found:
            found.append([])
        if not found[-1]:
            token = token.rsplit("/", 1)[-1]
            if not _PROGRAM.match(token):
                return None  # FOO=1 cmd, (subshell), <(…) and the like: ask
        found[-1].append(token)
    return [c for c in found if c] or None


def programs(command: str) -> list[str] | None:
    """The programs a shell command runs, in order; None when that cannot be said safely."""
    found = _commands(command)
    return [words[0] for words in found] if found else None


def _offerable(words: list[str]) -> bool:
    """Whether allowing this command's program for good would not allow arbitrary code,
    publishing or signing in. ``find`` and ``git`` check every word (``-exec`` and
    ``-c`` may come anywhere); the others their subcommand, the first non-option word."""
    program, rest = words[0], words[1:]
    if program in _RUNS_ANYTHING or _INTERPRETER.match(program):
        return False
    risky = _RISKY_SUBCOMMANDS.get(program)
    if risky is None:
        return True
    if program in ("find", "git"):
        return not any(w in risky for w in rest)
    sub = next((w for w in rest if not w.startswith("-")), "")
    return sub not in risky


def scopes(tool: str, args: dict[str, Any]) -> list[str] | None:
    """What a standing approval of this call would cover ("" = the whole tool);
    None when it cannot be offered."""
    if tool == "terminal_run":
        commands = _commands(str(args.get("command", "")))
        if not commands or not all(_offerable(words) for words in commands):
            return None
        found = [words[0] for words in commands]
        prefix = PACKAGES if args.get("network") == "packages" else ""
        return list(dict.fromkeys(prefix + p for p in found))
    if tool.startswith("github_"):
        repo = str(args.get("repo", "")).strip().casefold()
        return [repo] if repo else None
    if tool == "browser_screenshot":
        host = (urlsplit(str(args.get("url", ""))).hostname or "").casefold()
        return [host] if host else None
    if tool in ("agent_ask", "agent_tell"):
        agent = str(args.get("agent", "")).strip().casefold()
        return [agent] if agent else None
    return [""]


def rules(agent: Agent) -> list[dict[str, Any]]:
    value = (agent.permissions or {}).get("always") or []
    return [r for r in value if isinstance(r, dict) and isinstance(r.get("tool"), str)]


def covering(agent: Agent, tool: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """The standing approval that allows this call, if any."""
    own = [r for r in rules(agent) if r["tool"] == tool]
    if not own:
        return None
    if any(r.get("scope", "") == "" for r in own):
        return next(r for r in own if r.get("scope", "") == "")
    needed = scopes(tool, args)
    if not needed or needed == [""]:
        return None
    allowed = {str(r.get("scope", "")): r for r in own}

    def rule_for(scope: str) -> dict[str, Any] | None:
        # "npm with package downloads" also covers npm without network, never the reverse
        found = allowed.get(scope)
        if found is None and tool == "terminal_run" and not scope.startswith(PACKAGES):
            found = allowed.get(PACKAGES + scope)
        return found

    found = [rule_for(s) for s in needed]
    return found[0] if all(found) else None


def add(
    agent: Agent, tool: str, args: dict[str, Any], approval_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Remember the owner's "don't ask again" for this agent. Returns the new rules."""
    wanted = scopes(tool, args)
    if wanted is None:
        return []
    existing = rules(agent)
    have = {(r["tool"], str(r.get("scope", ""))) for r in existing}
    now = datetime.now(UTC).isoformat()
    new = [
        {
            "id": str(uuid.uuid4()),
            "tool": tool,
            "scope": s,
            "since": now,
            "approval_id": str(approval_id),
        }
        for s in wanted
        if (tool, s) not in have
    ]
    if new:
        agent.permissions = {**(agent.permissions or {}), "always": (existing + new)[-MAX_RULES:]}
    return new


def remove(agent: Agent, rule_id: str) -> dict[str, Any] | None:
    existing = rules(agent)
    gone = next((r for r in existing if r.get("id") == rule_id), None)
    if gone is not None:
        agent.permissions = {
            **(agent.permissions or {}),
            "always": [r for r in existing if r.get("id") != rule_id],
        }
    return gone
