"""«Как мне помогать»: 👍/👎 on answers and the owner's help rules (memory v3, PR 6). The
rules themselves — validation, evidence, proposals, rendering — live in ``memory/help.py``."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.memory import help as rules
from app.memory.profile import ensure_blocks, sync_help_style
from app.models.chat import Message
from app.models.help import HelpPreference, MessageFeedback
from app.models.persona import Persona
from app.schemas.help import (
    FeedbackIn,
    FeedbackOut,
    FeedbackResult,
    HelpPreferenceCreate,
    HelpPreferenceOut,
    HelpPreferencesOut,
    HelpPreferenceUpdate,
)
from app.services.audit import AuditService


class InvalidFeedback(AppError):
    status_code = 422
    code = "invalid_feedback"
    message = "This feedback does not fit the answer."


class RuleRejected(AppError):
    status_code = 422
    code = "help_rule_rejected"
    message = (
        "A rule can change how moloko answers — length, format, tone, language, how proactive — "
        "but never whether it mentions a mistake, a bug or a risk, and never makes it agree."
    )


class HelpService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- feedback ------------------------------------------------------------------------

    async def _answer(self, user_id: uuid.UUID, message_id: uuid.UUID) -> Message:
        message = await self.db.get(Message, message_id)
        if message is None or message.user_id != user_id:
            raise NotFound("Message not found.")
        if message.role != "assistant" or message.status != "completed":
            raise InvalidFeedback("Only a finished answer can be rated.")
        return message

    async def _question(self, answer: Message) -> str:
        row = await self.db.execute(
            select(Message.content)
            .where(
                Message.conversation_id == answer.conversation_id,
                Message.role == "user",
                Message.created_at <= answer.created_at,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return row.scalar_one_or_none() or ""

    async def feedback(
        self, user_id: uuid.UUID, message_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, MessageFeedback]:
        if not message_ids:
            return {}
        rows = await self.db.execute(
            select(MessageFeedback).where(
                MessageFeedback.user_id == user_id, MessageFeedback.message_id.in_(message_ids)
            )
        )
        return {f.message_id: f for f in rows.scalars()}

    async def set_feedback(
        self, user_id: uuid.UUID, message_id: uuid.UUID, body: FeedbackIn
    ) -> FeedbackResult:
        """Save 👍/👎 (replacing an earlier one). A note that states a rule becomes an active
        rule; chips are evidence, and a chip that repeated enough is proposed. Commits."""
        answer = await self._answer(user_id, message_id)
        reasons: list[str] = list(dict.fromkeys(body.reasons))
        wrong_side = [r for r in reasons if (r in rules.POSITIVE_REASONS) != (body.rating == 1)]
        if wrong_side:
            raise InvalidFeedback(details={"reasons": wrong_side})
        note = " ".join((body.note or "").split()) or None
        fb = (await self.feedback(user_id, [message_id])).get(message_id)
        if fb is None:
            fb = MessageFeedback(user_id=user_id, message_id=message_id)
            self.db.add(fb)
        fb.rating = body.rating
        fb.reasons = reasons
        fb.note = note
        fb.scope = rules.feedback_scope(await self._question(answer))
        fb.updated_at = datetime.now(UTC)
        await self.db.flush()

        pref: HelpPreference | None = None
        rejected: str | None = None
        if rules.note_states_rule(note):
            assert note is not None
            rejected = rules.rule_problem(note, self.settings.help_pref_max_chars)
            if rejected is None:
                pref = await rules.add_rule(
                    self.db,
                    user_id,
                    note,
                    scope=fb.scope,
                    source="feedback",
                    status="active",
                    settings=self.settings,
                    source_message_id=message_id,
                )
        proposed = await rules.propose_from_feedback(self.db, user_id, self.settings)
        if pref is not None:
            await sync_help_style(self.db, user_id, self.settings)
        await self.db.commit()
        return FeedbackResult(
            feedback=FeedbackOut.model_validate(fb),
            preference=await self._out(pref) if pref is not None else None,
            rule_rejected=rejected,
            proposed=[await self._out(p) for p in proposed],
        )

    async def clear_feedback(self, user_id: uuid.UUID, message_id: uuid.UUID) -> None:
        """Take a 👍/👎 back. Rules already made from it stay (they are listed and editable)."""
        message = await self.db.get(Message, message_id)
        if message is None or message.user_id != user_id:
            raise NotFound("Message not found.")
        await self.db.execute(
            delete(MessageFeedback).where(
                MessageFeedback.user_id == user_id, MessageFeedback.message_id == message_id
            )
        )
        await self.db.commit()

    # --- rules ---------------------------------------------------------------------------

    async def scopes(self, user_id: uuid.UUID) -> list[str]:
        keys = (
            await self.db.execute(select(Persona.key).where(Persona.user_id == user_id))
        ).scalars()
        return ["all", *rules.TOPICS, *sorted({k for k in keys if k} - set(rules.TOPICS))]

    async def _scope(self, user_id: uuid.UUID, scope: str) -> str:
        value = scope.strip().lower()
        if value not in await self.scopes(user_id):
            raise InvalidFeedback("Unknown scope.", details={"scope": scope})
        return value

    def _check(self, text: str) -> str:
        text = " ".join(text.split())
        problem = rules.rule_problem(text, self.settings.help_pref_max_chars)
        if problem == "truth":
            raise RuleRejected()
        if problem is not None:
            raise InvalidFeedback(
                f"At most {self.settings.help_pref_max_chars} characters.",
                details={"problem": problem, "max_chars": self.settings.help_pref_max_chars},
            )
        return text

    async def _out(self, pref: HelpPreference) -> HelpPreferenceOut:
        out = HelpPreferenceOut.model_validate(pref)
        if pref.source_message_id is not None:
            conv = (
                await self.db.execute(
                    select(Message.conversation_id).where(Message.id == pref.source_message_id)
                )
            ).scalar_one_or_none()
            out = out.model_copy(update={"source_conversation_id": conv})
        return out

    async def get(self, user_id: uuid.UUID, pref_id: uuid.UUID) -> HelpPreference:
        pref = await self.db.get(HelpPreference, pref_id)
        if pref is None or pref.user_id != user_id or pref.valid_to is not None:
            raise NotFound("Rule not found.")
        return pref

    async def list_rules(self, user_id: uuid.UUID) -> HelpPreferencesOut:
        rows = await self.db.execute(
            select(HelpPreference)
            .where(HelpPreference.user_id == user_id, HelpPreference.valid_to.is_(None))
            .order_by(HelpPreference.created_at.desc(), HelpPreference.id)
        )
        order = {"proposed": 0, "active": 1, "off": 2}
        prefs = sorted(rows.scalars(), key=lambda p: order.get(p.status, 3))
        blocks = await ensure_blocks(self.db, user_id)
        await self.db.commit()
        return HelpPreferencesOut(
            items=[await self._out(p) for p in prefs],
            profile_locked=blocks["help_style"].locked,
            scopes=await self.scopes(user_id),
            max_chars=self.settings.help_pref_max_chars,
        )

    async def _changed(self, user_id: uuid.UUID, pref: HelpPreference, action: str) -> None:
        await sync_help_style(self.db, user_id, self.settings)
        await AuditService(self.db).record(
            f"help_preference.{action}",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="help_preference",
            resource_id=str(pref.id),
            details={"status": pref.status, "scope": pref.scope},  # never the text
        )
        await self.db.commit()

    async def create(self, user_id: uuid.UUID, body: HelpPreferenceCreate) -> HelpPreferenceOut:
        text = self._check(body.text)
        scope = await self._scope(user_id, body.scope)
        pref = HelpPreference(
            user_id=user_id, text=text, scope=scope, source="owner", status="active", evidence=1
        )
        self.db.add(pref)
        await self.db.flush()
        await self._changed(user_id, pref, "created")
        return await self._out(pref)

    async def update(
        self, user_id: uuid.UUID, pref_id: uuid.UUID, body: HelpPreferenceUpdate
    ) -> HelpPreferenceOut:
        pref = await self.get(user_id, pref_id)
        if body.text is not None:
            pref.text = self._check(body.text)
        if body.scope is not None:
            pref.scope = await self._scope(user_id, body.scope)
        if body.status is not None:
            if pref.status == "proposed":
                raise Conflict("Accept or reject a proposed rule.")
            pref.status = body.status
        pref.updated_at = datetime.now(UTC)
        await self.db.flush()
        await self._changed(user_id, pref, "updated")
        return await self._out(pref)

    async def decide(
        self, user_id: uuid.UUID, pref_id: uuid.UUID, accept: bool
    ) -> HelpPreferenceOut:
        """Accept (→ active) or reject (→ off: never proposed again from the same signal)."""
        pref = await self.get(user_id, pref_id)
        if pref.status != "proposed":
            raise Conflict("This rule is not waiting for your answer.")
        pref.status = "active" if accept else "off"
        pref.updated_at = datetime.now(UTC)
        await self.db.flush()
        await self._changed(user_id, pref, "accepted" if accept else "rejected")
        return await self._out(pref)

    async def delete(self, user_id: uuid.UUID, pref_id: uuid.UUID) -> None:
        pref = await self.get(user_id, pref_id)
        await self.db.delete(pref)
        await self.db.flush()
        await self._changed(user_id, pref, "deleted")
