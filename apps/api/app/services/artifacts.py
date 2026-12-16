"""Artifacts: pages an agent or the chat makes for the owner — a report, a chart, a dashboard,
a small interactive app, a document — viewed inside moloko, with every version kept.

Agents reach this through their tools (``tools/builtin/artifacts.py``: native runs, and Claude
Code / Codex tasks over the task MCP), the chat through its dispatcher
(``services/chat_artifacts.py``), the owner through ``api/v1/artifacts.py``. A change is a new
version; the older ones stay readable. Archive and restore are the way out and back.

The content is agent-written and so untrusted (invariant 13): the web app shows html and svg
only from ``view_document`` in a sandboxed frame under ``VIEW_CSP``, and markdown without raw
HTML (docs/decisions.md, «Artifacts»)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.events import bus
from app.models.artifact import Artifact, ArtifactVersion
from app.repositories.artifacts import ArtifactRepository
from app.schemas.artifacts import ArtifactOut, ArtifactVersionInfo
from app.services.audit import AuditService

KINDS = ("html", "markdown", "svg")
TITLE_MAX = 200
NOTE_MAX = 500

# The served document may run its own inline script and style, and show inline images and
# fonts — nothing else: no network (connect, images, fonts, frames, forms), no base URL. The
# ``sandbox`` directive makes the document an opaque origin even when it is opened directly
# rather than in the web app's sandboxed frame, so it never reads moloko's cookies or calls
# its API. Only moloko's own pages may frame it.
VIEW_CSP = "; ".join(
    (
        "default-src 'none'",
        "script-src 'unsafe-inline'",
        "style-src 'unsafe-inline'",
        "img-src data: blob:",
        "font-src data:",
        "media-src data: blob:",
        "connect-src 'none'",
        "form-action 'none'",
        "base-uri 'none'",
        "frame-ancestors 'self'",
        "sandbox allow-scripts",
    )
)
VIEW_HEADERS = {
    "Content-Security-Policy": VIEW_CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "private, no-store",
}
# An svg is shown inside a small HTML page, so it scales to the frame's width.
_SVG_PAGE = (
    '<!doctype html><html><head><meta charset="utf-8"><style>'
    "html,body{margin:0;background:#fff}svg{display:block;max-width:100%;height:auto}"
    "</style></head><body>\n"
)


class ArtifactTooLarge(AppError):
    status_code = 413
    code = "artifact_too_large"
    message = "The artifact is too large."


class ArtifactInvalid(AppError):
    status_code = 422
    code = "artifact_invalid"
    message = "The artifact is not valid."


@dataclass(frozen=True)
class Origin:
    """What made a version: an agent's task run, a chat answer, or the owner."""

    actor: Literal["agent", "user", "system"] = "system"
    agent_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None


def view_document(kind: str, content: str) -> tuple[str, str]:
    """(media type, body) of a version as the sandboxed frame loads it."""
    if kind == "html":
        return "text/html; charset=utf-8", content
    if kind == "svg":
        return "text/html; charset=utf-8", _SVG_PAGE + content + "\n</body></html>"
    return "text/plain; charset=utf-8", content


class ArtifactService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.repo = ArtifactRepository(db)
        self.audit = AuditService(db)

    # --- reading ------------------------------------------------------------------------

    async def get(self, user_id: uuid.UUID, artifact_id: uuid.UUID) -> Artifact:
        artifact = await self.repo.get(user_id, artifact_id)
        if artifact is None:
            raise NotFound("Artifact not found.")
        return artifact

    async def rows(
        self,
        user_id: uuid.UUID,
        *,
        archived: bool | None = False,
        task_id: uuid.UUID | None = None,
        conversation_id: uuid.UUID | None = None,
        limit: int = 200,
    ) -> list[Artifact]:
        """Newest change first; ``task_id`` / ``conversation_id``: those with a version made
        there."""
        return await self.repo.find(
            user_id,
            archived=archived,
            task_id=task_id,
            conversation_id=conversation_id,
            limit=limit,
        )

    async def list_artifacts(self, user_id: uuid.UUID, **filters: Any) -> list[ArtifactOut]:
        return await self._out(user_id, await self.rows(user_id, **filters))

    async def out(self, user_id: uuid.UUID, artifact_id: uuid.UUID) -> ArtifactOut:
        [out] = await self._out(user_id, [await self.get(user_id, artifact_id)])
        return out

    async def _out(self, user_id: uuid.UUID, rows: list[Artifact]) -> list[ArtifactOut]:
        versions: dict[uuid.UUID, list[ArtifactVersionInfo]] = {}
        for v in await self.repo.versions(user_id, [a.id for a in rows]):
            versions.setdefault(v.artifact_id, []).append(ArtifactVersionInfo.model_validate(v))
        return [
            ArtifactOut.model_validate(a).model_copy(update={"versions": versions.get(a.id, [])})
            for a in rows
        ]

    async def version(
        self, user_id: uuid.UUID, artifact_id: uuid.UUID, version: int | None = None
    ) -> tuple[Artifact, ArtifactVersion]:
        """A version with its content (the newest when ``version`` is None)."""
        artifact = await self.get(user_id, artifact_id)
        row = await self.repo.version(user_id, artifact_id, version or artifact.version)
        if row is None:
            raise NotFound("This version of the artifact does not exist.")
        return artifact, row

    # --- writing (the caller commits: ``commit``) ---------------------------------------

    async def commit(self) -> None:
        await bus.commit(self.db)

    def _check_content(self, kind: str, content: str) -> None:
        if not content.strip():
            raise ArtifactInvalid("The artifact's content is empty.")
        size = len(content.encode())
        if size > self.settings.artifact_max_bytes:
            raise ArtifactTooLarge(
                f"The artifact is {size} bytes; at most {self.settings.artifact_max_bytes} "
                "are allowed (ARTIFACT_MAX_BYTES)."
            )
        if kind == "svg" and "<svg" not in content[:2000].lower():
            raise ArtifactInvalid("An svg artifact must be an <svg> element.")

    async def create(
        self, user_id: uuid.UUID, title: str, kind: str, content: str, origin: Origin
    ) -> Artifact:
        title = " ".join(title.split())[:TITLE_MAX]
        if not title:
            raise ArtifactInvalid("The artifact needs a title.")
        if kind not in KINDS:
            raise ArtifactInvalid(f"The kind must be one of: {', '.join(KINDS)}.")
        self._check_content(kind, content)
        artifact = Artifact(id=uuid.uuid4(), user_id=user_id, title=title, kind=kind, version=1)
        self.db.add(artifact)
        await self.db.flush()
        await self._add_version(artifact, content, "", origin, "artifact.created")
        return artifact

    async def update(
        self,
        user_id: uuid.UUID,
        artifact_id: uuid.UUID,
        content: str,
        note: str,
        origin: Origin,
        title: str | None = None,
    ) -> Artifact:
        """A new version with ``content``; every older version stays."""
        artifact = await self.repo.get(user_id, artifact_id, for_update=True)
        if artifact is None:
            raise NotFound("Artifact not found.")
        if artifact.archived_at is not None:
            raise Conflict("This artifact is archived; the owner can restore it in Artifacts.")
        self._check_content(artifact.kind, content)
        if title is not None and " ".join(title.split()):
            artifact.title = " ".join(title.split())[:TITLE_MAX]
        artifact.version += 1
        artifact.updated_at = datetime.now(UTC)
        await self._add_version(artifact, content, note, origin, "artifact.updated")
        return artifact

    async def _add_version(
        self, artifact: Artifact, content: str, note: str, origin: Origin, action: str
    ) -> None:
        self.db.add(
            ArtifactVersion(
                artifact_id=artifact.id,
                user_id=artifact.user_id,
                version=artifact.version,
                content=content,
                note=" ".join(note.split())[:NOTE_MAX],
                agent_id=origin.agent_id,
                task_id=origin.task_id,
                run_id=origin.run_id,
                conversation_id=origin.conversation_id,
                message_id=origin.message_id,
            )
        )
        await self._record(artifact, action, origin, size=len(content.encode()))

    async def set_archived(
        self, user_id: uuid.UUID, artifact_id: uuid.UUID, archived: bool, origin: Origin
    ) -> Artifact:
        artifact = await self.repo.get(user_id, artifact_id, for_update=True)
        if artifact is None:
            raise NotFound("Artifact not found.")
        if (artifact.archived_at is not None) != archived:
            artifact.archived_at = datetime.now(UTC) if archived else None
            action = "artifact.archived" if archived else "artifact.restored"
            await self._record(artifact, action, origin)
        return artifact

    async def _record(
        self, artifact: Artifact, action: str, origin: Origin, size: int | None = None
    ) -> None:
        """The audit row and the event, in the caller's transaction (no title or content:
        personal details)."""
        details: dict[str, object] = {"kind": artifact.kind, "version": artifact.version}
        if size is not None:
            details["size"] = size
        if origin.task_id:
            details["task_id"] = str(origin.task_id)
        if origin.conversation_id:
            details["conversation_id"] = str(origin.conversation_id)
        await self.audit.record(
            action,
            "success",
            actor_type=origin.actor,
            actor_id=origin.agent_id
            if origin.actor == "agent"
            else artifact.user_id
            if origin.actor == "user"
            else None,
            user_id=artifact.user_id,
            resource_type="artifact",
            resource_id=str(artifact.id),
            details=details,
        )
        await bus.emit(
            self.db,
            user_id=artifact.user_id,
            type=action,
            payload={
                "artifact_id": str(artifact.id),
                "version": artifact.version,
                "archived": artifact.archived_at is not None,
                "conversation_id": str(origin.conversation_id) if origin.conversation_id else None,
                "message_id": str(origin.message_id) if origin.message_id else None,
            },
            agent_id=origin.agent_id,
            task_id=origin.task_id,
            run_id=origin.run_id,
        )
