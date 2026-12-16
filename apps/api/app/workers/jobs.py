"""ARQ job functions (importable without environment configuration)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.agents import team_sweep, waiting
from app.agents.executor import Executor
from app.core.config import Settings
from app.core.db import Database
from app.core.logging import configure_logging
from app.core.redis import create_redis
from app.events import outbox
from app.events.bus import EventPublisher, set_publisher
from app.orchestrator import mock_script  # noqa: F401 — registers offline mock replies
from app.orchestrator.plan_approval import expire_plan_approvals
from app.orchestrator.runtime import OrchestratorRuntime
from app.orchestrator.scheduler import after_task as scheduler_after_task
from app.orchestrator.scheduler import sweep_plans
from app.providers.gateway import ModelGateway
from app.push.dispatcher import push_sender
from app.runtimes.native import NativeRuntime
from app.sandbox.base import Sandbox
from app.sandbox.client import RunnerSandbox
from app.services.approvals import expire_due
from app.services.chat_stream import ChatStreamManager
from app.services.schedules import run_due as run_due_schedules
from app.services.workspaces import clean_task_workspaces
from app.tasks.queue import TaskEnqueuer, TaskQueue, task_job_id
from app.workers.recovery import recover, sweep_queued

logger = logging.getLogger("moloko.worker")


def make_sandbox(settings: Settings) -> Sandbox | None:
    """The code-execution backend (spec 16), or None when it is not configured."""
    if not settings.sandbox_url or settings.sandbox_runner_token is None:
        return None
    return RunnerSandbox(settings)


def build_executor(
    db: Database,
    gateway: ModelGateway,
    settings: Settings,
    queue: TaskEnqueuer | None,
    sandbox: Sandbox | None = None,
) -> Executor:
    """Executor with every runtime this server supports."""

    waiting.configure(settings)

    async def after_task(task_id: uuid.UUID) -> None:
        # Each hook on its own: a failing one must not stop the others. Plans and questions
        # first, then tasks waiting in line for a now free agent.
        for hook in (scheduler_after_task, team_sweep.after_task, waiting.after_task):
            try:
                await hook(db.sessionmaker, task_id, queue)
            except Exception:
                logger.exception("after_task_hook_failed", extra={"task_id": str(task_id)})

    return Executor(
        db.sessionmaker,
        gateway,
        settings,
        runtimes={
            "native": NativeRuntime(),
            "orchestrator": OrchestratorRuntime(),
        },
        after_task=after_task,
        sandbox=sandbox if sandbox is not None else make_sandbox(settings),
    )


async def startup(ctx: dict[str, Any]) -> None:
    settings: Settings = ctx["settings"]
    configure_logging(settings.log_level)
    db = Database(settings)
    redis = create_redis(settings.redis_url)
    set_publisher(EventPublisher(redis))
    queue = TaskQueue(settings.redis_url)
    gateway = ModelGateway(settings)
    ctx.update(
        run_slots=asyncio.Semaphore(settings.worker_max_runs),
        db=db,
        redis=redis,
        queue=queue,
        gateway=gateway,
        executor=build_executor(db, gateway, settings, queue),
        # Telegram answers are chat answers written here (outreach/telegram_chat.py).
        chat_streams=ChatStreamManager(db.sessionmaker, gateway, process="worker"),
    )
    await recover(db.sessionmaker, queue)
    failed = await ctx["chat_streams"].recover_after_restart()
    if failed:
        logger.warning("interrupted_generations_marked_failed", extra={"count": failed})
    from app.videos.pipeline import recover_renders

    await recover_renders(db.sessionmaker, queue)
    logger.info("worker_started")


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["chat_streams"].shutdown()
    await ctx["queue"].close()
    await ctx["redis"].aclose()
    await ctx["db"].dispose()
    set_publisher(None)
    logger.info("worker_stopped")


async def run_task(ctx: dict[str, Any], task_id: str) -> None:
    """One agent run. At most WORKER_MAX_RUNS at once, so long runs never take the slots of
    the scheduled jobs; a task over the limit stays queued and is enqueued again when a run
    ends (``after_job``)."""
    slots: asyncio.Semaphore = ctx["run_slots"]
    if slots.locked():
        logger.info("run_slots_full", extra={"task_id": task_id})
        return
    async with slots:
        await ctx["executor"].execute(uuid.UUID(task_id))


async def after_job(ctx: dict[str, Any]) -> None:
    """After a run's job has ended and its job id is free again: enqueue what is queued — a
    task that found no free run slot, or one queued again while its job was still running."""
    if not str(ctx.get("job_id", "")).startswith(task_job_id("")):
        return
    # A job that found no free slot ends with every slot still taken: enqueuing now would
    # only bounce again, in a loop. The run that frees a slot sweeps when its job ends.
    if ctx["run_slots"].locked():
        return
    try:
        await sweep_queued(ctx["db"].sessionmaker, ctx["queue"], 0)
    except Exception:  # noqa: BLE001 — the sweeper cron catches up
        logger.warning("after_job_sweep_failed")


async def render_video(ctx: dict[str, Any], render_id: str) -> None:
    """A video render (#68): one at a time; see app/videos/pipeline.py."""
    from app.videos.pipeline import Pipeline

    pipeline = Pipeline(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"], redis=ctx["redis"])
    await pipeline.run(uuid.UUID(render_id), ctx["queue"])


async def sweep(ctx: dict[str, Any]) -> None:
    settings: Settings = ctx["settings"]
    from app.videos.pipeline import requeue_stale

    await requeue_stale(ctx["db"].sessionmaker, ctx["queue"], settings.worker_requeue_after_seconds)
    count = await sweep_queued(
        ctx["db"].sessionmaker, ctx["queue"], settings.worker_requeue_after_seconds
    )
    if count:
        logger.info("requeued_stale_tasks", extra={"count": count})
    expired = await expire_due(ctx["db"].sessionmaker, ctx["queue"])
    if expired:
        logger.info("approvals_expired", extra={"count": expired})
    plans = await expire_plan_approvals(ctx["db"].sessionmaker, settings)
    if plans:
        logger.info("plan_approvals_expired", extra={"count": plans})
    # Agents asking agents: late questions withdrawn, answers delivered, waiting ones started.
    moved = await team_sweep.sweep(ctx["db"].sessionmaker, ctx["queue"])
    if moved:
        logger.info("agent_questions_moved", extra={"count": moved})
    # Plans waiting for parts that ended without a run, or for agents freed elsewhere.
    await sweep_plans(ctx["db"].sessionmaker, ctx["queue"])
    # Tasks waiting in line for their agent (a missed hook, a restart): started when free.
    await waiting.advance(ctx["db"].sessionmaker, ctx["queue"])


async def schedules(ctx: dict[str, Any]) -> None:
    """Every minute: start the scheduled tasks that are due (row-locked, see services/schedules)."""
    started = await run_due_schedules(ctx["db"].sessionmaker, ctx["queue"], ctx["settings"])
    if started:
        logger.info("schedules_started", extra={"count": started})


async def push_notifications(ctx: dict[str, Any]) -> None:
    """Every few seconds: the outbox relay — Web Push and Telegram notifications that are due
    (at least once; app/events/outbox.py)."""
    from app.outreach.engine import telegram_sender

    senders: dict[str, outbox.Sender] = {"push": push_sender, "telegram": telegram_sender}
    sent = await outbox.relay(ctx["db"].sessionmaker, ctx["settings"], senders)
    if sent:
        logger.info("outbox_sent", extra={"count": sent})


async def search_index(ctx: dict[str, Any]) -> None:
    """Every half minute: bring the search index up to date with memories, files and the
    work history (finished tasks, agent messages, chat messages)."""
    from app.search.index import index_all

    done = await index_all(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"])
    if done:
        logger.info("search_indexed", extra={"count": done})


async def profile_consolidation(ctx: dict[str, Any]) -> None:
    """Hourly: moloko rewrites the owner's unlocked profile blocks from changed facts
    (Sprint 12; at most every PROFILE_CONSOLIDATE_HOURS)."""
    from app.memory.profile import consolidate_due

    done = await consolidate_due(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"])
    if done:
        logger.info("profile_consolidated", extra={"count": done})


async def memory_sleep(ctx: dict[str, Any]) -> None:
    """Every 30 minutes: the nightly memory tidy-up for owners who are quiet and due."""
    from app.memory.sleep import sleep_due

    done = await sleep_due(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"])
    if done:
        logger.info("memory_sleep_ran", extra={"count": done})


async def projects_sort(ctx: dict[str, Any]) -> None:
    """Every two minutes: moloko sorts chats that went quiet into projects (#128)."""
    from app.services.project_sorter import sort_due

    done = await sort_due(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"])
    if done:
        logger.info("projects_sorted_chats", extra={"count": done})


async def outreach(ctx: dict[str, Any]) -> None:
    """Every minute: moloko's heartbeats and morning digests that are due (Sprint 14)."""
    from app.outreach.engine import run_due

    sent = await run_due(ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"])
    if sent:
        logger.info("outreach_sent", extra={"count": sent})


async def telegram_poll(ctx: dict[str, Any]) -> None:
    """Every 10 seconds: messages the owner wrote to their moloko bot in Telegram."""
    from app.outreach.telegram_chat import poll_telegram

    if ctx["settings"].outreach_enabled:
        await poll_telegram(
            ctx["db"].sessionmaker, ctx["gateway"], ctx["settings"], ctx["chat_streams"]
        )


async def github_login(ctx: dict[str, Any]) -> None:
    """Every 5 seconds: advance «Войти через GitHub» sign-ins waiting for the owner on
    github.com (each one no faster than GitHub's own interval)."""
    from app.services.github_login import poll_due

    await poll_due(ctx["db"].sessionmaker, ctx["settings"])


async def github_renewal(ctx: dict[str, Any]) -> None:
    """Every minute: renew expiring GitHub sign-ins that are due and tell the owner."""
    from app.services.github_renewal import renew_due

    await renew_due(ctx["db"].sessionmaker, ctx["settings"])


async def housekeeping(ctx: dict[str, Any]) -> None:
    """Hourly: delete files of old finished task workspaces (spec 16), stock clips of
    long-posted videos (#68) and expired sign-in sessions."""
    from app.services.auth import AuthService
    from app.services.videos import clean_old_media

    async with ctx["db"].sessionmaker() as db:
        cleaned = await clean_task_workspaces(db, ctx["settings"])
        await outbox.prune(db, ctx["settings"])
        await AuthService(db, ctx["settings"]).delete_expired_sessions()
        await db.commit()
        media = await clean_old_media(db, ctx["settings"])
        await db.commit()
    if cleaned:
        logger.info("workspaces_cleaned", extra={"count": cleaned})
    if media:
        logger.info("video_stock_cleaned", extra={"count": media})


async def system_alerts(ctx: dict[str, Any]) -> None:
    """Hourly: tell the owner (chat, push, Telegram) about a failed or old backup or a full
    disk, at most once a day each."""
    from app.outreach.alerts import check_storage

    told = await check_storage(ctx["db"].sessionmaker, ctx["settings"])
    if told:
        logger.info("system_alerts_sent", extra={"warnings": told})


CHESS_LOCK = "moloko:chess:analysis"
CHESS_TICK_SECONDS = 50  # analyse games for at most this long per minute


async def chess_tick(ctx: dict[str, Any]) -> None:
    """Every minute (when CHESS_URL is set): import the chess accounts that are due, then
    analyse queued games one at a time. The lock keeps one analysis at a time across ticks
    and workers, so a game still ``running`` when it is taken was left by a stopped worker."""
    import time
    from datetime import UTC, datetime

    from app.chess import service, sync
    from app.chess.client import ChessClient, ChessUnavailable

    settings: Settings = ctx["settings"]
    if not settings.chess_url:
        return
    sessionmaker = ctx["db"].sessionmaker
    lock_seconds = settings.chess_request_timeout_seconds * 4 + 600
    if not await ctx["redis"].set(CHESS_LOCK, "1", nx=True, ex=lock_seconds):
        return
    started = time.monotonic()
    try:
        added = await sync.sync_due(sessionmaker, settings)
        if added:
            logger.info("chess_games_imported", extra={"count": added})
        await service.requeue_running(sessionmaker)
        engine = ChessClient(settings)
        while time.monotonic() - started < CHESS_TICK_SECONDS:
            game_id = await service.claim_next(sessionmaker, settings, datetime.now(UTC))
            if game_id is None:
                break
            await service.analyse_game(sessionmaker, engine, ctx["gateway"], settings, game_id)
    except ChessUnavailable:
        logger.warning("chess_service_unavailable")
    finally:
        await ctx["redis"].delete(CHESS_LOCK)
