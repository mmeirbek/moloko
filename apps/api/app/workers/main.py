"""ARQ worker: executes agent runs in the background, independent of any browser.

arq app.workers.main.WorkerSettings
"""

from __future__ import annotations

from typing import Any, ClassVar

from arq import cron, func

from app.core.config import get_settings
from app.tasks.queue import RENDER_VIDEO_JOB, RUN_TASK_JOB, redis_settings
from app.workers.jobs import (
    after_job,
    chess_tick,
    github_login,
    github_renewal,
    housekeeping,
    memory_sleep,
    outreach,
    profile_consolidation,
    projects_sort,
    push_notifications,
    render_video,
    run_task,
    schedules,
    search_index,
    shutdown,
    startup,
    sweep,
    system_alerts,
    telegram_poll,
)

settings = get_settings()


async def _startup(ctx: dict[str, Any]) -> None:
    ctx["settings"] = settings
    await startup(ctx)


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        func(
            run_task,
            name=RUN_TASK_JOB,
            timeout=settings.run_timeout_seconds + 120,
            # A task's job id is free again as soon as its job ends (tasks/queue.py).
            keep_result=0,
            # A job cut off by a shutdown runs once more after the restart (the copy that
            # recovery's enqueue then finds): it claims the task only if it is still queued.
            max_tries=2,
        ),
        func(
            render_video,
            name=RENDER_VIDEO_JOB,
            # TTS + Whisper + downloads + ffmpeg; the render call has its own limit
            timeout=settings.render_timeout_seconds + settings.stt_timeout_seconds + 600,
            max_tries=1,
        ),
    ]
    cron_jobs: ClassVar[list[Any]] = [
        cron(sweep, second={0, 30}, run_at_startup=False, unique=True),
        cron(housekeeping, minute={17}, second={0}, run_at_startup=False, unique=True),
        cron(system_alerts, minute={23}, second={0}, run_at_startup=False, unique=True),
        cron(profile_consolidation, minute={47}, second={0}, run_at_startup=False, unique=True),
        cron(memory_sleep, minute={5, 35}, second={0}, run_at_startup=False, unique=True),
        cron(projects_sort, minute=set(range(1, 60, 2)), second={50}, unique=True),
        cron(outreach, second={20}, run_at_startup=False, unique=True),
        cron(telegram_poll, second=set(range(3, 60, 10)), run_at_startup=False, unique=True),
        cron(push_notifications, second=set(range(0, 60, 5)), run_at_startup=False, unique=True),
        cron(github_login, second=set(range(2, 60, 5)), run_at_startup=False, unique=True),
        cron(github_renewal, second={12}, run_at_startup=True, unique=True),
        cron(search_index, second={7, 37}, run_at_startup=True, unique=True),
        # At startup too: runs missed while the server was down start once (catch-up).
        cron(schedules, second={0}, run_at_startup=True, unique=True),
        # Chess (only with CHESS_URL): import due accounts, analyse queued games.
        cron(chess_tick, second={45}, run_at_startup=False, unique=True),
    ]
    on_startup = _startup
    on_shutdown = shutdown
    after_job_end = after_job
    redis_settings = redis_settings(settings.redis_url)
    max_jobs = settings.worker_max_jobs
    job_timeout = settings.run_timeout_seconds + 120
    max_tries = 1
    keep_result = 60
    health_check_interval = 30  # docker-compose.yml: the worker health check reads this key
    allow_abort_jobs = True
