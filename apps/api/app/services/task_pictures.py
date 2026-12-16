"""The owner's photos for agents: the owner wants to send photos into the chats with agents.

A picture sent to a task lives in its workspace's ``inbox/`` (task_files.py) and is named by
that path everywhere: the task (``extra.pictures``), an owner note (``pictures``), a saved
conversation (``ImagePart.ref``). The bytes are read only for the turn that sends them, so a
run's saved state stays small; the model gets them as images — image parts for the API
providers, image input for Claude Code and Codex (#142). A picture that is gone or cannot be
decoded by then is left out: the message text still names its path, and the agent can open
the file with its own tools.
"""

from __future__ import annotations

import asyncio
import base64
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import ChatMessage, ImagePart
from app.services.attachments import IMAGE, sniff
from app.services.images import ImageNotUsable, image_size, make_model_copy

INBOX = "inbox"
# What a model takes as is; anything else (HEIC) is shown as a JPEG copy.
MODEL_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
# Pictures of one request, in base64 characters, the newest first: the CLI services take
# bodies up to 32 MB, and so does Anthropic's API (as the chat's CLI_IMAGE_BUDGET).
IMAGE_BUDGET = 20_000_000
_HEAD = 1 << 16


class NotAPicture(AppError):
    status_code = 422
    code = "not_a_picture"
    message = "Only pictures in the task's inbox/ can go to the agent as images."


def _in_inbox(root: Path, path: str) -> Path | None:
    """The file ``path`` names, when it is a file right in the workspace's inbox/ (links
    that lead out of it do not count)."""
    try:
        full = (root / path).resolve()
    except (OSError, RuntimeError):
        return None
    if full.parent != (root / INBOX).resolve() or not full.is_file():
        return None
    return full


def _media(full: Path) -> str | None:
    """The picture's type from its first bytes (not its name); None for anything else."""
    with full.open("rb") as f:
        sniffed = sniff(f.read(_HEAD))
    return sniffed[1] if sniffed and sniffed[0] == IMAGE else None


def picture_paths(root: Path, paths: Sequence[str], limit: int) -> list[str]:
    """The owner's pictures for a message, checked: each one a picture in the inbox/, at most
    ``limit``. Raises NotAPicture otherwise (the client named something else)."""
    out = list(dict.fromkeys(p.strip() for p in paths if p.strip()))
    if len(out) > limit:
        raise NotAPicture(f"At most {limit} pictures go with one message.")
    for path in out:
        full = _in_inbox(root, path)
        if full is None or _media(full) is None:
            raise NotAPicture(details={"path": path[:200]})
    return out


def _in_workspace(root: Path, path: str) -> Path | None:
    """The file ``path`` names anywhere in the workspace (no ``..``, no symbolic links)."""
    from app.tools.base import ScopeError
    from app.workspaces.paths import resolve

    try:
        full = resolve(root, path, must_exist=True)
    except ScopeError:
        return None
    return full if full.is_file() else None


async def _image(settings: Settings, root: Path, path: str) -> ImagePart | None:
    """One picture as the model sees it: the file if it fits, else a smaller JPEG copy made
    in a sandboxed child process (services/images.py). Any picture in the workspace: the
    owner's (inbox/) and those a tool showed the agent (a screenshot, ``view_image``)."""
    full = _in_workspace(root, path)
    if full is None:
        return None
    try:
        size_bytes = full.stat().st_size
        with full.open("rb") as f:
            head = f.read(_HEAD)
    except OSError:
        return None
    sniffed = sniff(head)
    if not sniffed or sniffed[0] != IMAGE:
        return None
    media = sniffed[1]
    size = image_size(head, media)
    if (
        media in MODEL_TYPES
        and size is not None
        and max(size) <= settings.chat_image_model_max_side
        and size_bytes <= settings.chat_image_model_max_bytes
    ):
        data = await asyncio.to_thread(full.read_bytes)
        return ImagePart(media, base64.b64encode(data).decode(), ref=path)
    if size is not None and size[0] * size[1] > settings.chat_image_max_pixels:
        return None
    with tempfile.TemporaryDirectory(prefix="moloko-picture-") as folder:
        try:
            copy = await make_model_copy(full, Path(folder) / "picture", media, settings)
        except ImageNotUsable:
            return None
        data = await asyncio.to_thread(copy.path.read_bytes)
    return ImagePart(copy.media_type, base64.b64encode(data).decode(), ref=path)


def refs(paths: Sequence[str]) -> tuple[ImagePart, ...]:
    """Pictures named only by their paths (read when a request is sent: ``with_pictures``)."""
    return tuple(ImagePart("", "", ref=p) for p in paths)


async def with_pictures(
    settings: Settings,
    root: Path,
    messages: Sequence[ChatMessage],
    cache: dict[str, ImagePart | None] | None = None,
) -> tuple[ChatMessage, ...]:
    """The conversation with its pictures read: the newest first, within the request's
    limits (CHAT_IMAGES_PER_REQUEST, IMAGE_BUDGET, and AGENT_TOOL_IMAGES for those tools
    showed); older ones and those that cannot be read are left out of this request (their
    message still names the path). ``cache`` keeps what was read for the next request."""
    cache = {} if cache is None else cache
    keep: set[tuple[int, int]] = set()
    room, count = IMAGE_BUDGET, settings.chat_images_per_request
    from_tools = settings.agent_tool_images
    for mi in range(len(messages) - 1, -1, -1):
        images = messages[mi].images
        by_tool = messages[mi].role == "tool"
        for ii in range(len(images) - 1, -1, -1):
            if count <= 0 or (by_tool and from_tools <= 0):
                break
            ref = images[ii].ref
            if not ref:  # already read
                part: ImagePart | None = images[ii]
            else:
                if ref not in cache:
                    cache[ref] = await _image(settings, root, ref)
                part = cache[ref]
            if part is None or len(part.data_b64) > room:
                continue
            keep.add((mi, ii))
            room -= len(part.data_b64)
            count -= 1
            from_tools -= by_tool
    out: list[ChatMessage] = []
    for mi, m in enumerate(messages):
        if not m.images:
            out.append(m)
            continue
        loaded = []
        for ii, image in enumerate(m.images):
            if (mi, ii) in keep:
                loaded.append(cache[image.ref] if image.ref else image)
        out.append(replace(m, images=tuple(i for i in loaded if i is not None)))
    return tuple(out)


async def load_pictures(
    settings: Settings, root: Path, paths: Sequence[str]
) -> tuple[ImagePart, ...]:
    """Pictures for one CLI turn, read as ``with_pictures`` reads them."""
    if not paths:
        return ()
    (message,) = await with_pictures(settings, root, [ChatMessage(role="user", images=refs(paths))])
    return message.images
