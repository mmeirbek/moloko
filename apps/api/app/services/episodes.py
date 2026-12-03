"""The owner's episodes (Memory v3): list, edit, delete. Learning writes them in
``memory/learn.py``; the owner corrects them here."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.models.episode import Episode
from app.schemas.episodes import EpisodeUpdate
from app.services.audit import AuditService

REQUIRED = ("title", "what", "happened_at", "status")
TEXTS = ("title", "what", "feeling", "outcome")


class InvalidEpisode(AppError):
    status_code = 422
    code = "invalid_episode"
    message = "This episode is not valid."


class EpisodeService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.audit = AuditService(db)

    async def list_episodes(
        self, user_id: uuid.UUID, *, status: str | None, limit: int
    ) -> list[Episode]:
        """Open first, then the newest; withdrawn (``valid_to``) and private ones are not
        listed."""
        query = select(Episode).where(
            Episode.user_id == user_id, Episode.valid_to.is_(None), Episode.private.is_(False)
        )
        if status:
            query = query.where(Episode.status == status)
        query = query.order_by(
            (Episode.status == "open").desc(), Episode.happened_at.desc(), Episode.created_at.desc()
        ).limit(limit)
        return list((await self.db.execute(query)).scalars())

    async def _get(self, user_id: uuid.UUID, episode_id: uuid.UUID) -> Episode:
        episode = (
            await self.db.execute(select(Episode).where(Episode.id == episode_id).with_for_update())
        ).scalar_one_or_none()
        if episode is None or episode.user_id != user_id or episode.private:
            raise NotFound("Episode not found.")
        return episode

    def _value(self, key: str, value: Any) -> Any:
        if key in REQUIRED and value is None:
            raise InvalidEpisode(f"The episode's {key} cannot be empty.")
        if key in TEXTS and value is not None:
            value = value.strip() or None
            if value is None and key in REQUIRED:
                raise InvalidEpisode(f"The episode's {key} cannot be empty.")
            limit = self.settings.memory_entry_max_chars
            if value is not None and len(value) > limit:
                raise InvalidEpisode(
                    f"The text is too long (at most {limit} characters).",
                    code="memory_too_long",
                    details={"max_chars": limit, "chars": len(value)},
                )
        if key == "tags":
            value = list(dict.fromkeys(t.strip()[:40] for t in value or [] if t.strip()))
        return value

    async def update(
        self, user_id: uuid.UUID, episode_id: uuid.UUID, data: EpisodeUpdate
    ) -> Episode:
        episode = await self._get(user_id, episode_id)
        changed: list[str] = []
        for key in sorted(data.model_fields_set):
            value = self._value(key, getattr(data, key))
            if value != getattr(episode, key):
                setattr(episode, key, value)
                changed.append(key)
        if episode.happened_until is not None and episode.happened_until < episode.happened_at:
            raise InvalidEpisode("The episode cannot end before it starts.")
        if not episode.feeling and episode.valence is not None:
            episode.valence = None
            changed.append("valence")
        if changed:
            episode.updated_at = datetime.now(UTC)
            await self._audit("episode.updated", user_id, episode, changed=sorted(set(changed)))
        await bus.commit(self.db)
        return episode

    async def delete(self, user_id: uuid.UUID, episode_id: uuid.UUID) -> None:
        """The owner asked to forget it: the row goes (search drops it on its next pass)."""
        episode = await self._get(user_id, episode_id)
        await self._audit("episode.deleted", user_id, episode)
        await self.db.delete(episode)
        await bus.commit(self.db)

    async def _audit(
        self, action: str, user_id: uuid.UUID, episode: Episode, **details: object
    ) -> None:
        # Never the text: an episode can hold personal details.
        await self.audit.record(
            action,
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="episode",
            resource_id=str(episode.id),
            details={"created_by": episode.created_by, **details},
        )
