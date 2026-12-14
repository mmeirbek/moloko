"""Tier S for moloko: replay a case's sessions through the real pipeline on a throwaway
database, then ask the question the way the chat does.

Per case: a fresh owner (``eval-…``) with one OpenAI-compatible model (EVAL_* variables, price
0 so the budget guard never skips a step). Per session: a new chat; each owner message gets a
real answer from ``chat_prompt()`` at the session's clock; then reflection
(``learn_from_message(force=True)``) reads the session. After the sessions: the profile
rewrite and the search index. The question goes to a new chat with recall, like
``ChatService._start_answer``. The owner and everything under it are deleted afterwards.

Never point EVAL_DATABASE_URL at a real moloko database: the runner migrates it and writes to
it. Use a throwaway PostgreSQL with pgvector (see evals/README.md)."""

from __future__ import annotations

import asyncio
import os
import secrets
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.memory import profile
from app.memory.learn import learn_from_message
from app.memory.sleep import run_sleep
from app.models.chat import Conversation, Message
from app.models.provider import ModelConfig, Provider
from app.models.user import User
from app.personas.service import ensure_personas
from app.providers.base import ChatMessage, ChatRequest
from app.providers.gateway import ModelGateway, ModelTarget
from app.search.index import index_user
from app.services import chat_memory
from app.services.chat import chat_prompt
from evals.memory.cases import Case
from evals.memory.systems import Answer

REPLY_MAX_TOKENS = 400  # the replay's own answers: context for reflection, not graded


@dataclass
class Prepared:
    user_id: uuid.UUID
    persona_id: uuid.UUID | None
    target: ModelTarget


def eval_settings(database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        database_url=database_url,
        redis_url="redis://127.0.0.1:1/0",  # never used: no queue, no cache in the replay
        secret_key=secrets.token_urlsafe(40),
        app_encryption_key=secrets.token_urlsafe(40),
        environment="development",
        allow_paid_api_keys=True,  # the eval model is whatever EVAL_BASE_URL names
        memory_learn_enabled=True,
        memory_reflect_every_messages=1,
        chat_default_persona=False,
    )


async def migrate(database_url: str) -> None:
    from alembic import command
    from alembic.config import Config

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "migrations"))
    cfg.attributes["database_url"] = database_url
    cfg.attributes["configure_logger"] = False
    await asyncio.to_thread(command.upgrade, cfg, "head")


class MolokoSessions:
    name = "moloko"

    def __init__(
        self, database_url: str, base_url: str, api_key: str, model: str, *, sleep: bool = False
    ) -> None:
        if database_url == os.environ.get("DATABASE_URL"):
            raise SystemExit("EVAL_DATABASE_URL must be a throwaway database, not DATABASE_URL.")
        self.settings = eval_settings(database_url)
        self.gateway = ModelGateway(self.settings)
        self.engine: AsyncEngine = create_async_engine(database_url)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.base_url, self.api_key, self.model = base_url, api_key, model
        self.sleep = sleep  # a tidy-up pass after the sessions (memory/sleep.py)

    async def _owner(self) -> Prepared:
        async with self.sessions() as db:
            user = User(username=f"eval-{uuid.uuid4().hex[:12]}", password_hash="!")  # noqa: S106 — no login
            db.add(user)
            await db.flush()
            provider = Provider(
                user_id=user.id,
                kind="openai",
                name="eval",
                base_url=self.base_url,
                api_key_encrypted=self.gateway.secrets.encrypt(self.api_key),
            )
            db.add(provider)
            await db.flush()
            db.add(
                ModelConfig(
                    user_id=user.id,
                    provider_id=provider.id,
                    model=self.model,
                    is_default=True,
                    input_price_per_mtok=Decimal(0),
                    output_price_per_mtok=Decimal(0),
                )
            )
            personas = await ensure_personas(db, user.id)
            friend = next((p.id for p in personas if p.key == "friend"), None)
            await db.commit()
            target = await self.gateway.resolve(db, user.id, None)
        return Prepared(user.id, friend, target)

    async def _reply(
        self, db: AsyncSession, p: Prepared, history: list[ChatMessage], at: datetime
    ) -> str:
        built = await chat_prompt(db, self.settings, p.user_id, persona_id=p.persona_id, now=at)
        last = history[-1]
        result = await self.gateway.complete(
            p.target,
            ChatRequest(
                model=p.target.model,
                system=built.system,
                messages=(*history[:-1], replace(last, content=built.message(last.content))),
                max_tokens=REPLY_MAX_TOKENS,
            ),
        )
        return result.text or ""

    async def prepare(self, case: Case) -> object:
        p = await self._owner()
        last = None
        for session in case.sessions:
            start = datetime.fromisoformat(session.at)
            async with self.sessions() as db:
                conv = Conversation(
                    user_id=p.user_id,
                    title="eval",
                    persona_id=p.persona_id,
                    created_at=start,
                    last_message_at=start,
                )
                db.add(conv)
                await db.flush()
                history: list[ChatMessage] = []
                answer_id = None
                for i, text in enumerate(session.owner):
                    at = start + timedelta(minutes=3 * i)
                    db.add(self._message(conv, "user", text, at))
                    history.append(ChatMessage(role="user", content=text))
                    reply = await self._reply(db, p, history, at)
                    answer = self._message(conv, "assistant", reply, at + timedelta(minutes=1))
                    db.add(answer)
                    await db.flush()
                    answer_id = answer.id
                    history.append(ChatMessage(role="assistant", content=reply))
                await db.commit()
            await learn_from_message(
                self.sessions, self.gateway, self.settings, conv.id, answer_id, p.target, force=True
            )
            last = start
        if last is not None:
            await profile.consolidate(
                self.sessions, self.gateway, self.settings, p.user_id, now=last
            )
        async with self.sessions() as db:
            await index_user(db, self.gateway, self.settings, p.user_id)
            await db.commit()
        if self.sleep and last is not None:
            # The night after the last session; then the index follows what it changed.
            await run_sleep(
                self.sessions, self.gateway, self.settings, p.user_id, now=last + timedelta(hours=8)
            )
            async with self.sessions() as db:
                await index_user(db, self.gateway, self.settings, p.user_id)
                await db.commit()
        return p

    @staticmethod
    def _message(conv: Conversation, role: str, text: str, at: datetime) -> Message:
        return Message(
            conversation_id=conv.id,
            user_id=conv.user_id,
            role=role,
            content=text,
            status="completed",
            created_at=at,
            completed_at=at if role == "assistant" else None,
        )

    async def ask(self, prepared: object, case: Case) -> Answer:
        assert isinstance(prepared, Prepared)
        p = prepared
        now = datetime.fromisoformat(case.now)
        async with self.sessions() as db:
            conv = Conversation(
                user_id=p.user_id, title="eval", persona_id=p.persona_id, created_at=now
            )
            db.add(conv)
            await db.commit()
            recalled = await chat_memory.recall(
                self.engine,
                self.gateway,
                self.settings,
                p.user_id,
                conv.id,
                chat_memory.recall_queries([case.question]),
            )
            built = await chat_prompt(
                db,
                self.settings,
                p.user_id,
                persona_id=p.persona_id,
                recalled=recalled,
                cite=True,
                relevant=[r.id for r in recalled if r.type == "memory"],
                now=now,
                message=case.question,
            )
            owner, system, question = built.owner.text, built.system, built.message(case.question)
            recall_chars = len(
                chat_memory.recall_block(
                    recalled, self.settings.chat_recall_max_chars, len(built.owner.facts) + 1
                )[0]
            )
        result = await self.gateway.complete(
            p.target,
            ChatRequest(
                model=p.target.model,
                system=system,
                messages=(ChatMessage(role="user", content=question),),
            ),
        )
        return Answer(
            text=result.text or "",
            memory_chars=len(owner) + recall_chars,
            tokens=(result.usage.input_tokens or 0) + (result.usage.output_tokens or 0),
        )

    async def forget(self, prepared: object) -> None:
        assert isinstance(prepared, Prepared)
        async with self.sessions() as db:
            await db.execute(delete(User).where(User.id == prepared.user_id))
            await db.commit()

    async def close(self) -> None:
        await self.engine.dispose()
