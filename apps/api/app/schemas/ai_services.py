from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AiServicesOut(BaseModel):
    provider_id: uuid.UUID | None  # the chosen provider (None = automatic)
    active_provider_id: uuid.UUID | None  # what is used right now
    active_provider_name: str | None
    available: bool  # semantic search (and provider voice) can use a provider
    # Voice input: the local Whisper service first, else the provider.
    voice_available: bool
    voice_engine: Literal["local", "provider"] | None
    voice_model: str | None  # the model that turns speech into text right now
    # The local service: off (STT_URL empty) | ready | loading | missing (model not
    # downloaded yet) | error | unreachable — and its model.
    local_stt_status: Literal["off", "ready", "loading", "missing", "error", "unreachable"]
    local_stt_model: str | None
    # The local model Russian and English speech goes to when it is not Whisper (GigaAM).
    local_stt_ru_en_model: str | None = None
    # Search by meaning: the local embedding model (EMBED_URL) first, else the provider.
    # search_engine None = nothing can embed right now (search by words only).
    search_engine: Literal["local", "provider"] | None
    search_model: str | None  # the model that embeds texts right now
    # The local embedding service: off (EMBED_URL empty) | ready | loading | unreachable.
    local_embed_status: Literal["off", "ready", "loading", "unreachable"]
    local_embed_model: str | None
    transcription_model: str
    embedding_model: str
    embedding_dimensions: int
    semantic_search: bool


class AiServicesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: uuid.UUID | None = None
    transcription_model: str | None = Field(default=None, max_length=128)
    embedding_model: str | None = Field(default=None, max_length=128)
    embedding_dimensions: int | None = Field(default=None, ge=64, le=4096)
    semantic_search: bool = True


class Transcript(BaseModel):
    text: str
