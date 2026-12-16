"""Provider-neutral request/response types and the ModelProvider contract."""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal, Protocol

Role = Literal["user", "assistant", "tool"]
ErrorKind = Literal[
    "auth_failed",
    "rate_limited",
    "timeout",
    "unavailable",
    "busy",
    "bad_request",
    "model_not_found",
    "cancelled",
    "unknown",
]


@dataclass(frozen=True)
class ModelInfo:
    id: str
    display_name: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ImagePart:
    """An image sent to a vision model (base64, never logged)."""

    media_type: str  # image/png | image/jpeg | image/webp | image/gif
    data_b64: str = field(repr=False)
    # Where it is kept when the bytes are read only for the request (an agent's saved
    # conversation keeps "inbox/photo.jpg", not the picture). Never sent to a provider.
    ref: str = ""


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str = ""
    images: tuple[ImagePart, ...] = ()  # role="user": attached pictures; "tool": shown by it
    tool_calls: tuple[ToolCall, ...] = ()  # assistant asking to call tools
    tool_call_id: str | None = None  # role="tool": result for this call
    is_error: bool = False  # role="tool": the tool failed


@dataclass(frozen=True)
class RemoteTools:
    """moloko's tools served over MCP (HTTP) for a provider that runs its own agent (Claude
    Code): where they are and the short-lived key of this answer (never logged)."""

    url: str
    key: str = field(repr=False)


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: tuple[ChatMessage, ...]
    system: str | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    tools: tuple[ToolSpec, ...] = ()
    # A spoken conversation (voice mode): the first words matter more than depth. A provider
    # may answer faster for it (Claude Code: no tools, low effort, a process started ahead).
    voice: bool = False
    # moloko's tools for a provider that cannot take ``tools`` (it runs its own agent).
    remote_tools: RemoteTools | None = None
    # An answer in a conversation with the owner. A provider that runs its own agent uses its
    # own tools only then; anything else (a plan, a summary) is a plain model reply.
    chat: bool = False


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None = None  # uncached input (Anthropic reports cache tokens apart)
    output_tokens: int | None = None
    cache_write_tokens: int | None = None  # prompt-cache writes (priced above plain input)
    cache_read_tokens: int | None = None  # prompt-cache reads (priced far below input)


@dataclass(frozen=True)
class ChatResult:
    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage = field(default_factory=Usage)
    stop_reason: str | None = None
    model: str | None = None


CHARS_PER_TOKEN = 4  # a conservative average for estimates (most models: 3.5 to 4.5)


PIXELS_PER_IMAGE_TOKEN = 750  # Anthropic's published estimate; OpenAI's tiles cost less
UNKNOWN_IMAGE_TOKENS = 1600  # a picture whose size cannot be read from its header


def image_tokens(img: ImagePart) -> int:
    """About what a picture costs as input tokens, from its size in its header."""
    from app.services.images import image_size

    try:
        head = base64.b64decode(img.data_b64[:87_384])  # the first 64 KB
    except ValueError:
        return UNKNOWN_IMAGE_TOKENS
    size = image_size(head, img.media_type)
    if not size:
        return UNKNOWN_IMAGE_TOKENS
    return -(-size[0] * size[1] // PIXELS_PER_IMAGE_TOKEN)


def worst_case_usage(req: ChatRequest) -> Usage:
    """The most a request is billed when its answer never arrives (stopped, timed out): its
    text at about 4 characters a token, its pictures by their size, and a whole
    ``max_tokens`` answer."""
    chars = len(req.system or "") + sum(
        len(m.content) + sum(len(json.dumps(c.arguments)) for c in m.tool_calls)
        for m in req.messages
    )
    chars += sum(len(t.description) + len(json.dumps(t.input_schema)) for t in req.tools)
    pictures = sum(image_tokens(i) for m in req.messages for i in m.images)
    return Usage(
        input_tokens=-(-chars // CHARS_PER_TOKEN) + pictures, output_tokens=req.max_tokens or 0
    )


@dataclass(frozen=True)
class ChatChunk:
    """A streaming event: text deltas and finished tool calls, then exactly one final chunk
    with ``result`` (whose ``tool_calls`` repeats every call)."""

    text: str = ""
    tool_call: ToolCall | None = None
    result: ChatResult | None = None


def result_chunks(result: ChatResult) -> list[ChatChunk]:
    """A whole answer as the chunks ``stream()`` would have yielded."""
    chunks = [ChatChunk(text=result.text)] if result.text else []
    chunks += [ChatChunk(tool_call=call) for call in result.tool_calls]
    return [*chunks, ChatChunk(result=result)]


def parse_tool_arguments(raw: str | None) -> dict[str, Any]:
    """A model's tool arguments; malformed JSON is kept for the tool's validation error."""
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw": raw}
    return value if isinstance(value, dict) else {"_value": value}


ERROR_MESSAGES: dict[str, str] = {
    "auth_failed": "The provider rejected the API key. Check it in Settings → AI providers.",
    "rate_limited": "The provider is rate-limiting requests. Try again in a moment.",
    "timeout": "The provider did not answer in time.",
    "unavailable": "The provider is unavailable right now. Try again later.",
    # One run at a time (Claude Code, Codex): never retried, the run in the way may take long.
    "busy": "The model is busy with another run. Send it again when that run has finished.",
    "bad_request": "The provider rejected the request.",
    "model_not_found": "The provider does not know this model.",
    "cancelled": "The request was cancelled.",
    "unknown": "The provider request failed.",
}


class ProviderError(Exception):
    """A normalised provider failure. ``message`` is safe to show to the user."""

    RETRYABLE: ClassVar[frozenset[str]] = frozenset({"rate_limited", "timeout", "unavailable"})

    def __init__(
        self, kind: ErrorKind, detail: str | None = None, *, provider: str | None = None
    ) -> None:
        self.kind: ErrorKind = kind
        self.detail = detail  # technical; for logs only
        self.provider = provider
        super().__init__(ERROR_MESSAGES[kind])

    @property
    def message(self) -> str:
        return ERROR_MESSAGES[self.kind]

    @property
    def retryable(self) -> bool:
        return self.kind in self.RETRYABLE


def error_kind_for_status(status: int) -> ErrorKind:
    if status in (401, 403):
        return "auth_failed"
    if status == 404:
        return "model_not_found"
    if status == 408:
        return "timeout"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "unavailable"
    return "bad_request"


class ModelProvider(Protocol):
    name: str

    async def list_models(self) -> list[ModelInfo]: ...

    async def complete(self, req: ChatRequest) -> ChatResult: ...

    def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]: ...

    async def aclose(self) -> None: ...
