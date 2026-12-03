"""Turns events into Web Push messages: the outbox's ``push`` channel (app/events/outbox.py).

``notice_for`` decides which events notify and gives each notice its key (the outbox's dedupe
key); ``push_sender`` sends one to every device that wants that kind. Notices older than
``MAX_AGE`` are skipped (a retry that comes too late is not worth a buzz).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.events.outbox import DeliveryFailed, Outcome
from app.models.agent import Agent
from app.models.event import AgentEvent, OutboxItem
from app.models.tooling import PushSubscription
from app.push import texts
from app.push.webpush import host_allowed, push_subject, send
from app.services.push import PushUnavailable, vapid_keys

logger = logging.getLogger("moloko.push")

MAX_AGE = timedelta(minutes=15)
TITLES = {
    "ru": {
        "approval": "Нужно ваше одобрение",
        "approvalNamed": "{name} ждёт вашего одобрения",
        "taskDone": "Готово: {task}",
        "taskDonePlain": "Задача выполнена",
        "taskFailed": "Сломалось: {task}",
        "taskFailedPlain": "Задача не выполнена",
        "taskQuestion": "Агент ждёт вашего ответа",
        "taskQuestionNamed": "{name} ждёт вашего ответа",
        "budget": "Месячный лимит расходов исчерпан",
        "moloko": "moloko",
        "planApproval": "План ждёт вашего одобрения",
        "agentBudget": "«{name}»: бюджет агента на месяц исчерпан",
    },
    "en": {
        "approval": "Your approval is needed",
        "approvalNamed": "{name} needs your approval",
        "taskDone": "Done: {task}",
        "taskDonePlain": "Task done",
        "taskFailed": "Didn't work out: {task}",
        "taskFailedPlain": "Task failed",
        "taskQuestion": "An agent is waiting for your answer",
        "taskQuestionNamed": "{name} is waiting for your answer",
        "budget": "The monthly cost limit is used up",
        "moloko": "moloko",
        "planApproval": "A plan needs your approval",
        "agentBudget": "{name}: the agent's monthly budget is used up",
    },
}


@dataclass(frozen=True)
class Notice:
    kind: str
    key: str
    subject: str  # task title / costs line (the raw text; shortened when sent)
    url: str
    percent: int = 0
    title: str = ""  # TITLES key when it differs from ``kind``
    name: str = ""  # the agent's name
    tool: str = ""  # approvals: which tool, and its arguments (worded in texts.py)
    args: dict[str, Any] = field(default_factory=dict)
    error_code: str = ""  # failed tasks
    summary: str = ""  # finished tasks: the short result, or the question the agent asks
    agent_id: str = ""  # tasks: whose name to look up
    tag: str = ""  # notifications with one tag replace each other (default: the key)


def notice_for(event: AgentEvent, now: datetime) -> Notice | None:
    """Same rules as the in-app notifications (apps/web/lib/notifications/rules.ts)."""
    if now - event.created_at > MAX_AGE:
        return None
    payload: dict[str, Any] = event.payload or {}
    if event.type == "approval.required":
        approval = payload.get("approval") or {}
        if not approval.get("id"):
            return None
        task_id = approval.get("task_id")
        return Notice(
            "approval",
            f"approval:{approval['id']}",
            str(approval.get("summary", "")),
            "/approvals",
            name=str(approval.get("agent_name") or "")[:100],
            tool=str(approval.get("tool_name") or ""),
            args=dict(approval.get("args") or {}),
            # one notification per task: the next request replaces the previous one
            tag=f"approval:task:{task_id}" if task_id else "",
        )
    if event.type == "plan.approval_required":  # Sprint 18: spec first
        task = payload.get("task") or {}
        if not task.get("id"):
            return None
        return Notice(
            "approval",
            f"plan:{task['id']}",
            str(task.get("title", "")),
            f"/tasks/{task['id']}",
            title="planApproval",
            tag=f"approval:task:{task['id']}",
        )
    if event.type == "moloko.reached_out":  # Sprint 14: moloko writes first
        if not payload.get("message_id"):
            return None
        return Notice(
            "moloko",
            f"moloko:{payload['message_id']}",
            str(payload.get("text", "")),
            f"/chat/{payload.get('conversation_id', '')}",
            tag="moloko",
        )
    if event.type == "budget.warning" and int(payload.get("percent", 0)) < 100:
        return None  # only a used-up budget stops agents (owner: notify when something broke)
    if event.type == "budget.warning" and payload.get("scope") == "agent":
        percent = int(payload.get("percent", 0))
        agent_id = str(payload.get("agent_id", ""))
        return Notice(
            "budget",
            f"budget:{payload.get('month')}:{agent_id}:{percent}",
            f"${payload.get('spent_usd')} / ${payload.get('limit_usd')}",
            f"/office/agents/{agent_id}",
            percent,
            title="agentBudget",
            name=str(payload.get("agent_name", ""))[:100],
        )
    if event.type == "budget.warning":
        percent = int(payload.get("percent", 0))
        return Notice(
            "budget",
            f"budget:{payload.get('month')}:{percent}",
            f"${payload.get('spent_usd')} / ${payload.get('limit_usd')}",
            "/settings/costs",
            percent,
        )
    if event.type in ("task.completed", "task.failed"):
        task = payload.get("task") or {}
        if not task.get("id") or task.get("parent_task_id"):
            return None  # subtasks are part of a bigger job
        done = event.type == "task.completed"
        result = str(task.get("result") or "") if done else ""
        question = texts.owner_question(result)
        return Notice(
            "taskDone" if done else "taskFailed",
            f"task:{task['id']}:{event.type}",
            str(task.get("title", "")),
            f"/tasks/{task['id']}",
            title="taskQuestion" if question else "",
            summary=question or texts.result_summary(result),
            error_code="" if done else str(task.get("error_code") or ""),
            agent_id=str(task.get("agent_id") or event.agent_id or ""),
        )
    return None


async def push_sender(
    db: AsyncSession, settings: Settings, item: OutboxItem, event: AgentEvent
) -> Outcome:
    """The outbox's Web Push channel: one notice to every subscribed device that wants it."""
    notice = notice_for(event, datetime.now(UTC))
    if notice is None:
        return "skipped"  # too old by now
    [notice] = await _with_agent_names(db, [notice])
    rows = await db.execute(
        select(PushSubscription).where(PushSubscription.user_id == event.user_id)
    )
    allowed = settings.push_allowed_hosts
    subs = [
        sub
        for sub in rows.scalars()
        if notice.kind in (sub.kinds or []) and host_allowed(sub.endpoint, allowed)
    ]
    if not subs:
        return "skipped"
    try:
        keys = await vapid_keys(db, settings, event.user_id)
    except PushUnavailable:
        return "skipped"
    results = [await _deliver(db, sub, notice, keys, settings) for sub in subs]
    if "ok" in results:
        return "sent"
    if "error" in results:
        raise DeliveryFailed("no push service accepted it")
    return "skipped"  # every browser dropped its subscription


async def _with_agent_names(db: AsyncSession, notices: list[Notice]) -> list[Notice]:
    """Task notices say whose task it was."""
    ids: set[uuid.UUID] = set()
    for n in notices:
        try:
            if n.agent_id and not n.name:
                ids.add(uuid.UUID(n.agent_id))
        except ValueError:
            continue
    if not ids:
        return notices
    rows = await db.execute(select(Agent.id, Agent.name).where(Agent.id.in_(ids)))
    names = {str(i): name for i, name in rows.all()}
    return [
        replace(n, name=names.get(n.agent_id, n.name)[:100]) if n.agent_id else n for n in notices
    ]


def render(notice: Notice, locale: str) -> tuple[str, str]:
    """The notification's title and text in the owner's language: who, and what in plain
    words — never a raw command, file contents or a long path."""
    titles = TITLES.get(texts.lang(locale), TITLES["ru"])
    if notice.kind == "approval" and notice.title == "planApproval":
        return titles["planApproval"], texts.short_text(notice.subject)
    if notice.kind == "approval":
        title = (
            titles["approvalNamed"].format(name=notice.name) if notice.name else titles["approval"]
        )
        body = (
            texts.approval_text(locale, notice.tool, notice.args)
            if notice.tool
            else texts.short_text(notice.subject)
        )
        return title, body
    if notice.kind in ("taskDone", "taskFailed"):
        # Which task in the title; who and the short result (or why it failed) in the text.
        # An answer that ends with a question: the agent waits for the owner's reply.
        if notice.title == "taskQuestion":
            title = (
                titles["taskQuestionNamed"].format(name=notice.name)
                if notice.name
                else titles["taskQuestion"]
            )
            return title, notice.summary
        task = texts.short_text(notice.subject, texts.TASK_IN_TITLE_MAX)
        title = titles[notice.kind].format(task=task) if task else titles[f"{notice.kind}Plain"]
        detail = (
            notice.summary
            if notice.kind == "taskDone"
            else texts.failure_reason(locale, notice.error_code)
        )
        body = f"{notice.name}: {detail}" if notice.name and detail else notice.name or detail
        return title, body
    if notice.kind == "moloko":
        return titles["moloko"], texts.short_text(notice.subject, 300)
    title = titles[notice.title or notice.kind].format(percent=notice.percent, name=notice.name)
    return title, texts.short_text(notice.subject, 300)


async def _deliver(
    db: AsyncSession, sub: PushSubscription, notice: Notice, keys: Any, settings: Settings
) -> Literal["ok", "gone", "error"]:
    title, body = render(notice, sub.locale)
    tag = notice.tag or notice.key
    payload: dict[str, object] = {"title": title, "body": body[:300], "url": notice.url, "tag": tag}
    topic = hashlib.sha256(tag.encode()).hexdigest()[:32]
    try:
        status = await send(
            sub.endpoint,
            sub.p256dh,
            sub.auth,
            payload,
            keys,
            subject=push_subject(settings.push_contact, settings.webauthn_origins),
            ttl=settings.push_ttl_seconds,
            urgency="high" if notice.kind in ("approval", "budget") else "normal",
            topic=topic,
        )
    except Exception as exc:  # noqa: BLE001 — a push service being down must not stop the worker
        logger.warning("push_send_failed", extra={"error": type(exc).__name__})
        status = 0
    fresh = await db.get(PushSubscription, sub.id)
    if fresh is None:
        return "gone"
    if status in (404, 410):  # the browser dropped the subscription
        await db.delete(fresh)
        return "gone"
    if 200 <= status < 300:
        fresh.last_sent_at, fresh.failures = datetime.now(UTC), 0
        return "ok"
    fresh.failures += 1
    if fresh.failures >= 20:
        await db.delete(fresh)
        return "gone"
    return "error"
