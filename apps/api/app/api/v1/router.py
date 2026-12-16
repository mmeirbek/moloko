"""API v1 routing.

Every new module router goes into ``protected`` — it requires a valid session for
every route. Only the explicit allow-list in ``public`` is reachable anonymously;
``tests/test_route_protection.py`` fails if anything else is.

Never set ``include_in_schema=False`` on a route: that test discovers routes
through the OpenAPI schema, so a hidden route would escape the check.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import require_auth
from app.api.v1 import (
    agent_git,
    agents,
    ai_services,
    artifacts,
    auth,
    chat_mcp,
    chats,
    chess,
    chess_coach,
    claude_code,
    codex,
    coding,
    costs,
    episodes,
    events,
    health,
    help,
    ide,
    memories,
    memory_sleep,
    memory_used,
    outreach,
    owner_settings,
    passkeys,
    personas,
    planner,
    profile,
    projects,
    providers,
    push,
    runs,
    schedules,
    search,
    skills,
    speech,
    system,
    tasks,
    tokens,
    tooling,
    videos,
    voice_chat,
)

public = APIRouter()
public.include_router(health.router)
public.include_router(auth.public_router)
public.include_router(passkeys.public_router)

protected = APIRouter(dependencies=[Depends(require_auth)])
protected.include_router(auth.protected_router)
protected.include_router(passkeys.protected_router)
protected.include_router(providers.router)
protected.include_router(codex.router)
protected.include_router(claude_code.router)
protected.include_router(chats.router)
protected.include_router(voice_chat.router)
protected.include_router(agents.router)
protected.include_router(tasks.router)
protected.include_router(events.router)
protected.include_router(system.router)
protected.include_router(owner_settings.router)
protected.include_router(runs.router)
protected.include_router(schedules.router)
protected.include_router(planner.router)
protected.include_router(artifacts.router)
protected.include_router(memories.router)
protected.include_router(memory_used.router)
protected.include_router(episodes.router)
protected.include_router(profile.router)
protected.include_router(help.router)
protected.include_router(memory_sleep.router)
protected.include_router(personas.router)
protected.include_router(projects.router)
protected.include_router(outreach.router)
protected.include_router(speech.router)
protected.include_router(coding.router)
protected.include_router(tokens.router)
protected.include_router(skills.router)
protected.include_router(push.router)
protected.include_router(costs.router)
protected.include_router(chess.router)
protected.include_router(chess_coach.router)
protected.include_router(ai_services.router)
protected.include_router(search.router)
protected.include_router(videos.router)
protected.include_router(tooling.tools_router)
protected.include_router(tooling.approvals_router)
protected.include_router(tooling.integrations_router)
protected.include_router(tooling.mcp_router)
protected.include_router(tooling.workspaces_router)
protected.include_router(tooling.audit_router)
protected.include_router(tooling.task_tools_router)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(public)
api_router.include_router(protected)
# Sprint 17: the IDE bridge authenticates every route with a personal access token
# (Authorization: Bearer), not the session cookie — still never anonymous (the route test checks
# 401 without credentials). CSRF does not apply to it (core/middleware.py).
api_router.include_router(ide.router)
# A chat answer's tools for Claude Code (MCP): a short-lived key minted for that answer
# (Authorization: Bearer mcc_…), never the session cookie or anonymous; exempt from CSRF.
api_router.include_router(chat_mcp.router)
# git for agents' tasks run by Claude Code: a task key (Authorization: Bearer mgt_…), never
# the session cookie or anonymous; exempt from CSRF (services/agent_github.py).
api_router.include_router(agent_git.router)

# Paths (method, path) that may be called without a session.
PUBLIC_ROUTES = frozenset(
    {
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/health/live"),
        ("GET", "/api/v1/auth/csrf"),
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/logout"),
        # Signing in with a passkey replaces the password login, so it must work without a
        # session; adding, renaming and deleting passkeys stays protected.
        ("POST", "/api/v1/auth/passkeys/login/options"),
        ("POST", "/api/v1/auth/passkeys/login/verify"),
    }
)
