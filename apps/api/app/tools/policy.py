"""The permission check (spec 15.2). Runs in the backend before EVERY tool execution.

    authorize(agent, tool, args, context) -> ALLOW | REQUIRE_APPROVAL | DENY (+ reason)

1. The tool exists, is enabled and available, and is in ``agent.allowed_tools`` (or is
   one of the ``ALWAYS_ALLOWED`` history and checklist tools, or the agent has full access).
2. The arguments match the tool's schema and stay inside the allowed scope.
3. Category (possibly narrowed by the arguments) + autonomy level (spec 14.2):

   ============  ======  =================  =================
   level         read    write              sensitive
   ============  ======  =================  =================
   supervised    allow   approval           approval
   balanced      allow   allow              approval
   restricted    allow   approval           deny
   ============  ======  =================  =================

   Per-tool overrides in ``agent.permissions["tools"]`` can only be stricter
   (``"approve"`` or ``"deny"``). A standing approval the owner gave this agent
   («Одобрить и больше не спрашивать», ``app/tools/standing.py``) turns "approval" into
   "allow" for what it covers — never "deny", never past an "approve" override.
4. ``sensitive`` always needs approval (or is denied) — except under full access.
   A ``write`` tool marked ``no_approval`` (artifacts: it only changes moloko's own pages,
   owner decision) is allowed at every level; an "approve" or "deny" override still applies.
5. The decision and its reason are written to ``audit_logs``.

Full access («Полный доступ», the owner's decision — it deliberately changes spec 14.2 for
the persistent agents the owner picks, see docs/decisions.md): every tool that is enabled
and available may be used (no ``allowed_tools`` list), and read / write / sensitive are all
allowed without approval. Everything else above still applies: a missing, switched-off or
unavailable tool (MCP tools stay off until the owner enables them), the schema and scope
checks, and the owner's per-tool overrides for that agent ("deny" blocks, "approve" asks).
Only ``Agent.full_access`` grants it — it is never inherited by subagents or by agents
that are asked for help (they act under their own settings). A tool marked
``asks_under_full_access`` (merging a pull request, ``github_api`` changes) still needs
approval for its sensitive calls under full access; a standing approval covers them as usual.

Model output never changes this result: the model only proposes calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import jsonschema
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentType, AutonomyLevel
from app.core.errors import AppError
from app.models.agent import Agent
from app.services.audit import AuditService
from app.tools import standing
from app.tools.base import BaseTool, ScopeError, ToolCategory, ToolContext


class Verdict(StrEnum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str
    category: ToolCategory | None = None
    standing_rule: str | None = None  # the standing approval that allowed it


@dataclass(frozen=True)
class CatalogEntry:
    tool: BaseTool
    enabled: bool
    available: bool


# Read-only look-ups of the office's own history (owner request: agents can always check
# what was done), a look at a picture in the agent's own folder (the owner asked that agents
# see pictures; agents made before view_image existed do not list it), the task's checklist,
# which only changes what the owner sees, and artifacts (pages the owner views inside
# moloko). Every agent may use them without listing them in ``allowed_tools``; the owner can
# still switch them off for everyone, or block them for one agent ("deny").
ALWAYS_ALLOWED: tuple[str, ...] = (
    "work_search",
    "work_read",
    "view_image",
    "plan_update",
    "artifact_create",
    "artifact_update",
    "artifact_read",
    "artifact_list",
)

OVERRIDE_REASON = "The owner wants to approve every use of this tool."
FULL_ACCESS_ASKS_REASON = "The owner approves this action even under full access."


def may_use(agent: Agent, name: str) -> bool:
    return agent.full_access or name in (agent.allowed_tools or []) or name in ALWAYS_ALLOWED


def tool_override(agent: Agent, name: str) -> str | None:
    tools = (agent.permissions or {}).get("tools") or {}
    value = tools.get(name) if isinstance(tools, dict) else None
    return value if value in ("approve", "deny") else None


def _by_autonomy(level: str, category: ToolCategory) -> Decision:
    if category == ToolCategory.SENSITIVE:
        if level == AutonomyLevel.RESTRICTED.value:
            return Decision(
                Verdict.DENY, "Sensitive actions are not allowed at the restricted level.", category
            )
        return Decision(
            Verdict.REQUIRE_APPROVAL, "Sensitive actions always need approval.", category
        )
    if category == ToolCategory.WRITE:
        if level == AutonomyLevel.BALANCED.value:
            return Decision(Verdict.ALLOW, "Write action allowed at the balanced level.", category)
        return Decision(
            Verdict.REQUIRE_APPROVAL, f"Write actions need approval at the {level} level.", category
        )
    return Decision(Verdict.ALLOW, "Read action.", category)


def schema_error(schema: dict[str, Any], args: dict[str, Any]) -> str | None:
    try:
        jsonschema.validate(args, schema)
    except jsonschema.ValidationError as exc:
        where = "/".join(str(p) for p in exc.absolute_path)
        return f"{where + ': ' if where else ''}{exc.message}"[:300]
    except jsonschema.SchemaError:
        return "the tool's schema is invalid"
    return None


async def authorize(
    *,
    agent: Agent,
    name: str,
    entry: CatalogEntry | None,
    args: dict[str, Any],
    ctx: ToolContext,
    permission: str | None = None,
) -> Decision:
    """``permission``: the tool whose place in the agent's allowed tools and the owner's
    per-tool switch govern this call (default: the tool itself) — a Claude Code task's
    ``git push`` is governed by ``github_commit_files`` (services/agent_github.py)."""
    allowed_as = permission or name
    # 1. enabled + allowed
    if entry is None:
        return Decision(Verdict.DENY, f"There is no tool named '{name}'.")
    if not entry.enabled:
        return Decision(Verdict.DENY, "This tool is turned off.")
    if not entry.available:
        return Decision(Verdict.DENY, "This tool is not available right now (not configured).")
    if not may_use(agent, allowed_as):
        return Decision(Verdict.DENY, "This agent is not allowed to use this tool.")
    # 2. arguments + scope
    if not isinstance(args, dict):
        return Decision(Verdict.DENY, "Invalid arguments: expected an object.")
    error = schema_error(entry.tool.input_schema, args)
    if error:
        return Decision(Verdict.DENY, f"Invalid arguments: {error}")
    try:
        await entry.tool.check_scope(ctx, args)
    except ScopeError as exc:
        return Decision(Verdict.DENY, f"Outside the allowed scope: {exc}")
    # 3. + 4. category and autonomy
    category = await entry.tool.category_for(ctx, args)
    override = tool_override(agent, allowed_as)
    if override == "deny":
        return Decision(Verdict.DENY, "The owner blocked this tool for this agent.", category)
    if (
        agent.full_access
        and category == ToolCategory.SENSITIVE
        and entry.tool.asks_under_full_access
    ):
        decision = Decision(Verdict.REQUIRE_APPROVAL, FULL_ACCESS_ASKS_REASON, category)
    elif agent.full_access:
        decision = Decision(
            Verdict.ALLOW, f"Full access: {category.value} action allowed by the owner.", category
        )
    elif entry.tool.no_approval and category == ToolCategory.WRITE:
        decision = Decision(
            Verdict.ALLOW, "Only changes moloko's own pages: allowed without approval.", category
        )
    else:
        decision = _by_autonomy(agent.autonomy_level, category)
    if decision.verdict == Verdict.REQUIRE_APPROVAL and override != "approve":
        rule = standing.covering(agent, name, args)
        if rule is not None:
            decision = Decision(
                Verdict.ALLOW,
                "Allowed by the owner's standing approval for this agent "
                f"(since {str(rule.get('since', ''))[:10]}).",
                category,
                standing_rule=str(rule.get("id")),
            )
    if override == "approve" and decision.verdict == Verdict.ALLOW:
        decision = Decision(Verdict.REQUIRE_APPROVAL, OVERRIDE_REASON, category)
    return decision


def full_access_mark(agent: Agent) -> dict[str, bool]:
    """Audit details of a tool decision / execution under full access: ``{"full_access": true}``."""
    return {"full_access": True} if agent.full_access else {}


async def audit_decision(
    db: AsyncSession,
    *,
    agent: Agent,
    name: str,
    decision: Decision,
    args_digest: str,
    task_id: Any,
    run_id: Any,
) -> None:
    """Spec 15.2 step 5. Arguments are not stored here — only their hash."""
    await AuditService(db).record(
        "tool.authorized",
        "denied" if decision.verdict == Verdict.DENY else "success",
        actor_type="agent",
        actor_id=agent.id,
        user_id=agent.user_id,
        resource_type="tool",
        resource_id=name,
        details={
            "verdict": decision.verdict.value,
            "reason": decision.reason,
            "category": decision.category.value if decision.category else None,
            "autonomy": agent.autonomy_level,
            **full_access_mark(agent),
            **({"standing_approval": decision.standing_rule} if decision.standing_rule else {}),
            "args_hash": args_digest,
            "task_id": str(task_id),
            "run_id": str(run_id),
        },
    )


class CliModelNeedsFullAccess(AppError):
    status_code = 409
    code = "cli_model_needs_full_access"
    message = (
        "Claude Code and Codex models work with full access: their own shell, files and web "
        "inside their container, outside moloko's per-tool checks. Turn on «Полный доступ» "
        "for this agent first, or choose another model."
    )


def check_cli_model(agent: Agent, provider_kind: str) -> None:
    """An agent CLI (Claude Code, Codex) does an agent's task with its own tools, which
    allowed_tools and the autonomy level cannot limit — so only an agent with «Полный доступ»
    may work with one. The Orchestrator's own calls are plain replies without tools."""
    from app.providers.registry import runs_app_tools  # registry → providers, not at import

    if runs_app_tools(provider_kind) or agent.full_access:
        return
    if agent.agent_type == AgentType.ORCHESTRATOR.value:
        return
    raise CliModelNeedsFullAccess()
