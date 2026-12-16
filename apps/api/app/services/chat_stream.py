"""Runs assistant generations in the background and fans their tokens out.

A generation is an asyncio task owned by the API process — not by the HTTP request.
If the browser disconnects, the answer still completes and is saved; any device can
re-attach to a running generation (``subscribe``) or read the saved result later.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from redis.asyncio import Redis
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError, new_error_id
from app.events import bus
from app.memory import chat_tools
from app.models.chat import Conversation, Message
from app.providers.base import ChatRequest, ChatResult, ProviderError, Usage
from app.providers.gateway import ModelGateway, ModelTarget, estimate_cost
from app.schemas.chat import MessageOut
from app.services import chat_memory
from app.services.chat_handoff import Handoff, hand_to_agents, wants_agents, without_marker
from app.services.chat_tools_loop import Hooks, add_usage
from app.services.chat_tools_loop import answer as answer_with_tools
from app.services.voice_emotions import EmotionFilter
from app.services.voice_emotions import strip as strip_emotions
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.chat")

# shutdown: how long to wait for cancelled tasks, and how many times new ones may appear
_SHUTDOWN_WAIT_SECONDS = 10.0
_SHUTDOWN_ROUNDS = 5

StreamEvent = tuple[str, dict[str, Any]]
# Called for every event (e.g. to publish it to other devices). Must not raise.
EventHook = Callable[[uuid.UUID, StreamEvent], Awaitable[None]]

INTERRUPTED_CODE = "interrupted"
INTERRUPTED_MESSAGE = "The answer was interrupted because the server restarted."


CHARS_PER_TOKEN = 4  # a conservative average for estimates (most models: 3.5 to 4.5)


def estimate_usage(prompt_chars: int, answer_chars: int) -> Usage:
    """Tokens of an answer that was cut off before the provider reported its usage."""
    return Usage(
        input_tokens=-(-prompt_chars // CHARS_PER_TOKEN),
        output_tokens=-(-answer_chars // CHARS_PER_TOKEN),
    )


@dataclass
class StreamState:
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    parts: list[str] = field(default_factory=list)
    subscribers: set[asyncio.Queue[StreamEvent | None]] = field(default_factory=set)
    task: asyncio.Task[None] | None = None
    cancel_reason: Literal["user", "shutdown"] | None = None
    # Characters sent to the model: the estimate for an answer cut off before the provider
    # reported its usage (``estimate_usage``).
    prompt_chars: int = 0
    # Set when the chat may hand the message to the agents (services/chat_handoff).
    handoff: Handoff | None = None
    # Memory tools of this answer (memory/chat_tools.py); None = none offered.
    memory: chat_tools.ChatMemory | None = None
    # Steps before the current one (they called tools): their usage is already in the
    # ledger, and where the current step's text starts (for a cut-off estimate).
    earlier: Usage = field(default_factory=Usage)
    step_start: int = 0
    # Voice mode asked for emotion tags (issue #104): they are cut out of the text here.
    emotions: EmotionFilter | None = None
    # Voice mode: when the answer started, to log how long its first words took.
    voice_started: float | None = None

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def publish(self, event: StreamEvent) -> None:
        for queue in list(self.subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:  # a stuck reader must not block generation
                self.subscribers.discard(queue)

    def close(self) -> None:
        for queue in list(self.subscribers):
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(None)
        self.subscribers.clear()


class ChatStreamManager:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        gateway: ModelGateway,
        *,
        hook: EventHook | None = None,
        task_queue: Callable[[], TaskEnqueuer | None] | None = None,
        redis: Redis | None = None,
        process: Literal["api", "worker"],
    ) -> None:
        # Written on the answers this process streams (Message.generator).
        self.process = process
        self.sessionmaker = sessionmaker
        self.gateway = gateway
        # Where a Claude Code answer's memory tools are bound to its key (chat_mcp_memory).
        self.redis = redis
        self.hook = hook
        # The job queue for hand-offs of messages answered from the line (read when needed:
        # tests swap it after startup).
        self.task_queue = task_queue
        self._streams: dict[uuid.UUID, StreamState] = {}
        # Rolling summaries run after an answer, in the background (services/chat_memory).
        self._background: set[asyncio.Task[None]] = set()
        self._summarizing: set[uuid.UUID] = set()
        self._summarize_again: set[uuid.UUID] = set()
        self._learning: set[uuid.UUID] = set()  # chats with a memory-learning run going

    def get(self, message_id: uuid.UUID) -> StreamState | None:
        return self._streams.get(message_id)

    def start(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        target: ModelTarget,
        request: ChatRequest,
        handoff: Handoff | None = None,
        memory: chat_tools.ChatMemory | None = None,
        emotion_tags: bool = False,
        voice: bool = False,
    ) -> StreamState:
        state = StreamState(
            message_id=message_id,
            conversation_id=conversation_id,
            user_id=user_id,
            handoff=handoff,
            memory=memory,
            emotions=EmotionFilter() if emotion_tags else None,
            prompt_chars=len(request.system or "") + sum(len(m.content) for m in request.messages),
            voice_started=time.monotonic() if voice else None,
        )
        self._streams[message_id] = state
        state.task = asyncio.create_task(
            self._run(state, target, request), name=f"chat:{message_id}"
        )
        return state

    def subscribe(
        self, message_id: uuid.UUID
    ) -> tuple[asyncio.Queue[StreamEvent | None], str] | None:
        state = self._streams.get(message_id)
        if state is None:
            return None
        queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue(maxsize=10_000)
        state.subscribers.add(queue)
        return queue, state.text

    def unsubscribe(self, message_id: uuid.UUID, queue: asyncio.Queue[StreamEvent | None]) -> None:
        state = self._streams.get(message_id)
        if state is not None:
            state.subscribers.discard(queue)

    async def cancel(self, message_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        state = self._streams.get(message_id)
        if state is None or state.user_id != user_id or state.task is None or state.task.done():
            return False
        state.cancel_reason = "user"
        state.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await state.task
        return True

    async def shutdown(self) -> None:
        # Until nothing is left: a task cancelled here can have started another one (an answer
        # that finished starts its summary, the next message in line starts an answer), and
        # waiting for that one without cancelling it held the shutdown (seen in CI).
        for _ in range(_SHUTDOWN_ROUNDS):
            tasks = []
            for state in list(self._streams.values()):
                if state.task and not state.task.done():
                    state.cancel_reason = "shutdown"
                    state.task.cancel()
                    tasks.append(state.task)
            for task in list(self._background):  # a summary is redone after the next answer
                task.cancel()
                tasks.append(task)
            if not tasks:
                return
            # bounded: a task that ignores its cancellation must not hold the process for ever
            _, pending = await asyncio.wait(tasks, timeout=_SHUTDOWN_WAIT_SECONDS)
            if pending:
                logger.warning(
                    "chat_shutdown_tasks_left",
                    extra={"tasks": sorted(t.get_name() for t in pending)},
                )
                return
        logger.warning("chat_shutdown_rounds_exhausted")

    async def idle(self) -> None:
        """Wait until background work (summaries) is done — for tests and shutdown."""
        while self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    def learn_after_answer(
        self,
        conversation_id: uuid.UUID,
        answer_id: uuid.UUID | None,
        target: ModelTarget,
        *,
        force: bool = False,
    ) -> None:
        """Reflect on the owner's new messages in this chat (memory/learn.py) in the
        background; one run per chat at a time (a busy chat catches up next time)."""
        if not self.gateway.settings.memory_learn_enabled or conversation_id in self._learning:
            return
        self._learning.add(conversation_id)
        task = asyncio.create_task(
            self._learn(conversation_id, answer_id, target, force),
            name=f"memory-learn:{conversation_id}",
        )
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _learn(
        self,
        conversation_id: uuid.UUID,
        answer_id: uuid.UUID | None,
        target: ModelTarget,
        force: bool,
    ) -> None:
        from app.memory.learn import learn_from_message

        try:
            await learn_from_message(
                self.sessionmaker,
                self.gateway,
                self.gateway.settings,
                conversation_id,
                answer_id,
                target,
                force=force,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — learning is best-effort
            logger.warning(
                "memory_learn_failed",
                extra={
                    "conversation_id": str(conversation_id),
                    "error": type(exc).__name__,
                    "kind": getattr(exc, "kind", None),
                },
            )
        finally:
            self._learning.discard(conversation_id)

    def after_answer(self, conversation_id: uuid.UUID, target: ModelTarget) -> None:
        """Start the conversation's summary in the background (one at a time per chat;
        an answer that finishes meanwhile makes it run once more)."""
        if not self.gateway.settings.chat_summary_enabled:
            return
        if conversation_id in self._summarizing:
            self._summarize_again.add(conversation_id)
            return
        self._summarizing.add(conversation_id)
        task = asyncio.create_task(
            self._summarize(conversation_id, target), name=f"chat-summary:{conversation_id}"
        )
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _summarize(self, conversation_id: uuid.UUID, target: ModelTarget) -> None:
        try:
            while True:
                self._summarize_again.discard(conversation_id)
                try:
                    if await chat_memory.summarize_conversation(
                        self.sessionmaker,
                        self.gateway,
                        self.gateway.settings,
                        conversation_id,
                        target,
                    ):
                        # Messages just left the model's view: reflect on them now.
                        self.learn_after_answer(conversation_id, None, target, force=True)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 — retried after the next answer
                    logger.warning(
                        "chat_summary_failed",
                        extra={
                            "conversation_id": str(conversation_id),
                            "error": type(exc).__name__,
                            "kind": getattr(exc, "kind", None),
                        },
                    )
                    return
                if conversation_id not in self._summarize_again:
                    return
        finally:
            self._summarizing.discard(conversation_id)
            self._summarize_again.discard(conversation_id)

    async def _emit(self, state: StreamState, event: StreamEvent) -> None:
        state.publish(event)
        if self.hook is not None:
            try:
                await self.hook(state.conversation_id, event)
            except Exception:  # noqa: BLE001 — fan-out is best effort
                logger.warning("chat_hook_failed", extra={"message_id": str(state.message_id)})

    async def _text(self, state: StreamState, text: str) -> None:
        if state.emotions is None:
            await self._append(state, text)
            return
        for kind, piece in state.emotions.feed(text):
            if kind == "text":
                await self._append(state, piece)
            else:  # the colour of what follows; `at` = where it starts in the clean text
                await self._emit(
                    state,
                    (
                        "message.emotion",
                        {
                            "message_id": str(state.message_id),
                            "emotion": piece,
                            "at": len(state.text),
                        },
                    ),
                )

    async def _append(self, state: StreamState, text: str) -> None:
        if state.voice_started is not None and not state.parts:
            ms = round((time.monotonic() - state.voice_started) * 1000)
            logger.info("voice_first_text", extra={"ms": ms})
        first = not state.parts
        state.parts.append(text)
        await self._emit(
            state, ("message.delta", {"message_id": str(state.message_id), "text": text})
        )
        if first:
            # Other devices learn once that an answer started and attach to its stream; its
            # tokens are not sent to every tab over the WebSocket (stream-only, not stored).
            await bus.publish_ephemeral(
                state.user_id,
                "chat.message_started",
                {
                    "conversation_id": str(state.conversation_id),
                    "message_id": str(state.message_id),
                },
            )

    async def _step_done(
        self, state: StreamState, target: ModelTarget, result: ChatResult, nxt: ChatRequest
    ) -> None:
        """A step that called tools ended: its cost goes to the ledger now (a later cut-off
        must not lose it), and the next step is what a cut-off estimate counts."""
        from app.services import usage as ledger

        async with self.sessionmaker() as db:
            await ledger.record(
                db,
                user_id=state.user_id,
                target=target,
                usage=result.usage,
                source="chat",
                conversation_id=state.conversation_id,
            )
            await bus.commit(db)
            state.earlier = add_usage(state.earlier, result.usage)
            state.prompt_chars = len(nxt.system or "") + sum(len(m.content) for m in nxt.messages)
            state.step_start = len(state.text)
            # The monthly limit stops the next step too (the answer fails with the reason).
            await ledger.ensure_within_budget(db, state.user_id, target)

    async def _answer(
        self, state: StreamState, target: ModelTarget, request: ChatRequest
    ) -> ChatResult | None:
        memory = state.memory

        async def run_call(call: Any) -> chat_tools.Outcome:
            assert memory is not None
            return await chat_tools.run(
                self.sessionmaker, self.gateway, self.gateway.settings, memory, call
            )

        async def on_op(op: dict[str, Any]) -> None:
            await self._emit(
                state, ("message.memory_op", {"message_id": str(state.message_id), **op})
            )

        async def on_step(result: ChatResult, nxt: ChatRequest) -> None:
            await self._step_done(state, target, result, nxt)

        async def on_text(text: str) -> None:
            await self._text(state, text)

        return await answer_with_tools(
            lambda req: self.gateway.stream(target, req),
            request,
            memory,
            run_call,
            self.gateway.settings.chat_memory_tool_steps,
            Hooks(on_text=on_text, on_op=on_op, on_step=on_step),
        )

    async def _run(self, state: StreamState, target: ModelTarget, request: ChatRequest) -> None:
        try:
            result = await self._answer(state, target, request)
            silent = result is not None and not (result.text or "").strip()
            if result is not None and not state.text.strip() and (result.tool_calls or silent):
                # No answer to show: never a blank success.
                await self._finish(
                    state,
                    target,
                    "failed",
                    result=result,
                    error=(
                        "memory_tool_steps",
                        "The model kept searching memory without answering. Ask again.",
                        new_error_id(),
                    )
                    if result.tool_calls
                    else (
                        "empty_answer",
                        "The model sent an empty answer. Ask again.",
                        new_error_id(),
                    ),
                )
                return
            await self._finish(state, target, "completed", result=result)
        except ProviderError as exc:
            await self._finish(
                state, target, "failed", error=(f"provider_{exc.kind}", exc.message, new_error_id())
            )
        except AppError as exc:  # the budget ran out between tool steps
            await self._finish(
                state, target, "failed", error=(exc.code, exc.message, new_error_id())
            )
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if task is not None:
                task.uncancel()
            if state.cancel_reason == "user":
                await self._finish(state, target, "cancelled")
            else:
                await self._finish(
                    state,
                    target,
                    "failed",
                    error=(INTERRUPTED_CODE, INTERRUPTED_MESSAGE, new_error_id()),
                )
        except Exception:
            error_id = new_error_id()
            logger.exception("chat_generation_failed", extra={"error_id": error_id})
            await self._finish(
                state,
                target,
                "failed",
                error=(
                    "internal_error",
                    "Something went wrong while generating the answer.",
                    error_id,
                ),
            )
        finally:
            state.close()
            self._streams.pop(state.message_id, None)

    async def _hand_off(
        self, state: StreamState, target: ModelTarget, result: ChatResult | None
    ) -> bool:
        """The answer asked for the agents: start them, tell the browser. False = they could
        not take it (the answer then fails with a reason)."""
        assert state.handoff is not None
        try:
            task_id, run_id = await hand_to_agents(
                self.sessionmaker,
                user_id=state.user_id,
                conversation_id=state.conversation_id,
                answer_id=state.message_id,
                handoff=state.handoff,
                settings=self.gateway.settings,
            )
        except AppError as exc:
            logger.info("chat_handoff_refused", extra={"code": exc.code})
            return False
        if result is not None:
            from app.services import usage as ledger

            async with self.sessionmaker() as db:
                await ledger.record(
                    db,
                    user_id=state.user_id,
                    target=target,
                    usage=result.usage,
                    source="chat",
                    conversation_id=state.conversation_id,
                )
                await bus.commit(db)
        await self._emit(
            state,
            (
                "message.handed_off",
                {
                    "message_id": str(state.message_id),
                    "task_id": str(task_id),
                    "run_id": str(run_id) if run_id else None,
                },
            ),
        )
        self.next_in_line(state.user_id, state.conversation_id)
        return True

    async def _finish(
        self,
        state: StreamState,
        target: ModelTarget,
        status: Literal["completed", "failed", "cancelled"],
        *,
        result: ChatResult | None = None,
        error: tuple[str, str, str] | None = None,
    ) -> None:
        now = datetime.now(UTC)
        if state.emotions is not None:
            rest = state.emotions.flush()  # held back as a possible tag: it was text after all
            if rest:
                await self._append(state, rest)
        text = state.text if result is None or not result.text else result.text
        if state.emotions is not None:
            text = strip_emotions(text)
        if status == "completed" and state.handoff is not None and wants_agents(text):
            if await self._hand_off(state, target, result):
                return
            error = (
                "handoff_failed",
                "The agents could not take this now (work is stopped) — send it again later.",
                new_error_id(),
            )
            status, text = "failed", ""
        text = without_marker(text)
        values: dict[str, Any] = {"status": status, "content": text, "completed_at": now}
        if result is not None:
            total = add_usage(state.earlier, result.usage)  # every step of the answer
            values["input_tokens"] = total.input_tokens
            values["output_tokens"] = total.output_tokens
            values["cost_usd"] = estimate_cost(target, total)
            if result.model:
                values["model"] = result.model
        if error is not None:
            values["error_code"], values["error_message"], values["error_id"] = error
            logger.warning(
                "chat_generation_error",
                extra={"error_id": error[2], "code": error[0], "message_id": str(state.message_id)},
            )
        try:
            async with self.sessionmaker() as db:
                await db.execute(
                    update(Message).where(Message.id == state.message_id).values(**values)
                )
                await db.execute(
                    update(Conversation)
                    .where(Conversation.id == state.conversation_id)
                    .values(last_message_at=now)
                )
                message = await db.get(Message, state.message_id)
                payload = (
                    MessageOut.model_validate(message).model_dump(mode="json") if message else {}
                )
                from app.services import usage as ledger

                if result is not None:
                    await ledger.record(
                        db,
                        user_id=state.user_id,
                        target=target,
                        usage=result.usage,
                        source="chat",
                        conversation_id=state.conversation_id,
                    )
                elif status == "cancelled" or len(state.text) > state.step_start:
                    # Cut off mid-way: the provider bills it, but never reported usage.
                    await ledger.record(
                        db,
                        user_id=state.user_id,
                        target=target,
                        usage=estimate_usage(
                            state.prompt_chars, len(state.text) - state.step_start
                        ),
                        source="chat",
                        conversation_id=state.conversation_id,
                        basis="estimate",
                    )
                # The final message is persisted as an event in the same transaction (spec 10.3).
                await bus.emit(
                    db,
                    user_id=state.user_id,
                    type="chat.message_completed",
                    payload={"conversation_id": str(state.conversation_id), "message": payload},
                )
                await bus.commit(db)
        except Exception:
            logger.exception("chat_persist_failed", extra={"message_id": str(state.message_id)})
            return
        name = "message.completed" if status == "completed" else "message.failed"
        await self._emit(state, (name, {"message": payload}))
        if status == "completed":
            self.after_answer(state.conversation_id, target)
            self.learn_after_answer(state.conversation_id, state.message_id, target)
        if state.cancel_reason != "shutdown":
            self.next_in_line(state.user_id, state.conversation_id)

    def next_in_line(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
        """Answer the next message waiting in this chat (in the background)."""
        task = asyncio.create_task(
            self._answer_next(user_id, conversation_id), name=f"chat-next:{conversation_id}"
        )
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _answer_next(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
        from app.services.chat import ChatService  # chat → chat_stream at import time

        try:
            async with self.sessionmaker() as db:
                await ChatService(db, self.gateway.settings, self.gateway).answer_next(
                    user_id,
                    conversation_id,
                    self,
                    self.task_queue() if self.task_queue is not None else None,
                )
        except Exception:
            logger.exception(
                "chat_next_in_line_failed", extra={"conversation_id": str(conversation_id)}
            )

    async def recover_after_restart(self) -> int:
        """At startup nothing of this process can be generating: its leftover answers were
        interrupted (failed, never completed — and open chats are told), and chats with
        messages in line go on. Returns how many answers were marked interrupted."""
        mine = Message.generator == self.process
        if self.process == "api":
            mine = or_(mine, Message.generator.is_(None))
        async with self.sessionmaker() as db:
            rows = list(
                (
                    await db.execute(
                        select(Message).where(Message.status == "streaming", mine).with_for_update()
                    )
                ).scalars()
            )
            for row in rows:
                row.status, row.completed_at = "failed", datetime.now(UTC)
                row.error_code, row.error_message = INTERRUPTED_CODE, INTERRUPTED_MESSAGE
                row.error_id = new_error_id()
                await db.flush()
                await bus.emit(
                    db,
                    user_id=row.user_id,
                    type="chat.message_completed",
                    payload={
                        "conversation_id": str(row.conversation_id),
                        "message": MessageOut.model_validate(row).model_dump(mode="json"),
                    },
                )
            await bus.commit(db)
            waiting = (
                await db.execute(
                    select(Message.user_id, Message.conversation_id)
                    .where(Message.status == "queued", Message.role == "user")
                    .distinct()
                )
            ).all()
        for user_id, conversation_id in waiting:  # messages sent in a row: answers go on
            self.next_in_line(user_id, conversation_id)
        return len(rows)
