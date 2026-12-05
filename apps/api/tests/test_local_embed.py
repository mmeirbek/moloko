"""Search by meaning with the local embedding model (`embed`, EMBED_URL) first, else the
owner's provider; a query meets only chunks of its own model; a backfill goes in batches."""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text

from app.models import SearchChunk, UsageRecord, User
from app.providers.mock_provider import mock_vector
from app.search.index import index_user
from app.services import embed
from app.services.users import UserService
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    add_mock_model,
    csrf_headers,
    logged_in_client,
)
from tests.test_memory import remember

LOCAL = "local:BAAI/bge-m3"
DIMS = 1024


class FakeEmbed:
    """Stands in for the `embed` service (text-embeddings-inference's HTTP API)."""

    def __init__(self) -> None:
        self.up = True
        self.fail = False
        self.batches: list[list[str]] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        if not self.up:
            raise httpx2.ConnectError("embed is down", request=request)
        if request.url.path == "/health":
            return httpx2.Response(200)
        if self.fail:
            return httpx2.Response(500, json={"error": "boom"})
        body = json.loads(request.content)
        texts = body["input"]
        self.batches.append(texts)
        data = [
            {"object": "embedding", "index": i, "embedding": mock_vector(t, DIMS)}
            for i, t in enumerate(texts)
        ]
        tokens = sum(len(t.split()) for t in texts)
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": data,
                "model": body["model"],
                "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
            },
        )


@pytest.fixture
def fake_embed(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeEmbed]:
    fake = FakeEmbed()
    monkeypatch.setattr(embed, "_transport", httpx2.MockTransport(fake.handler))
    embed.forget()
    yield fake
    embed.forget()


async def owner_app(app_factory: AppFactory, **overrides: Any) -> tuple[FastAPI, User]:
    settings: dict[str, Any] = {"embed_url": "http://embed:8300", "embed_health_cache_seconds": 0}
    settings.update(overrides)
    app = await app_factory(**settings)
    async with app.state.db.sessionmaker() as db:
        owner = await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    return app, owner


async def reindex(app: FastAPI, user: User) -> int:
    async with app.state.db.sessionmaker() as db:
        return await index_user(db, app.state.gateway, app.state.settings, user.id)


async def chunk_models(app: FastAPI) -> dict[str | None, int]:
    async with app.state.db.sessionmaker() as db:
        rows = await db.execute(select(SearchChunk.model, func.count()).group_by(SearchChunk.model))
        return {model: count for model, count in rows.all()}


async def search(client: Any, q: str) -> list[dict[str, Any]]:
    resp = await client.get("/api/v1/search", params={"q": q})
    assert resp.status_code == 200, resp.text
    hits: list[dict[str, Any]] = resp.json()["hits"]
    return hits


async def test_local_model_first_without_any_provider(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory)
    async with logged_in_client(app) as client:
        info = (await client.get("/api/v1/ai/settings")).json()
        assert info["search_engine"] == "local" and info["local_embed_status"] == "ready"
        assert info["search_model"] == "BAAI/bge-m3" and info["available"] is False

        note = (
            await remember(client, title="Молоко", content="Молоко на ферме: цена 90 рублей.")
        ).json()
        await remember(client, title="Garden", content="Tomatoes need water every day.")
        assert await reindex(app, owner) == 2
        assert await chunk_models(app) == {LOCAL: 2}
        assert await reindex(app, owner) == 0  # nothing changed

        hits = await search(client, "dairy cost")
        assert hits[0]["source_id"] == note["id"] and hits[0]["mode"] == "semantic"
        assert fake_embed.batches[-1] == ["dairy cost"]

    async with app.state.db.sessionmaker() as db:
        rows = list((await db.execute(select(UsageRecord))).scalars())
    assert rows and all(
        r.provider_kind == "local" and r.cost_usd == Decimal(0) and r.source == "search"
        for r in rows
    )


async def test_provider_is_used_when_no_local_model(app_factory: AppFactory) -> None:
    app, owner = await owner_app(app_factory, embed_url="")
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        info = (await client.get("/api/v1/ai/settings")).json()
        assert info["search_engine"] == "provider" and info["local_embed_status"] == "off"
        note = (await remember(client, title="Молоко", content="Молоко: цена 90.")).json()
        await reindex(app, owner)
        assert set(await chunk_models(app)) == {info["embedding_model"]}
        hits = await search(client, "dairy cost")
        assert hits[0]["source_id"] == note["id"] and hits[0]["mode"] == "semantic"


async def test_a_down_local_model_pauses_vectors_and_then_backfills(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory)
    async with logged_in_client(app) as client:
        await add_mock_model(client)  # a provider exists, but the index never switches to it
        fake_embed.up = False
        info = (await client.get("/api/v1/ai/settings")).json()
        assert info["local_embed_status"] == "unreachable"
        assert info["search_engine"] == "provider"
        note = (await remember(client, title="Молоко", content="Молоко: цена 90.")).json()
        await remember(client, title="Garden", content="Tomatoes need water.")
        assert await reindex(app, owner) == 2
        assert await chunk_models(app) == {None: 2}  # text only, no provider vectors
        assert await reindex(app, owner) == 0  # and no churn while it is down
        hits = await search(client, "молоко")
        assert hits[0]["source_id"] == note["id"] and hits[0]["mode"] == "words"

        fake_embed.up = True  # back: the chunks without vectors get them
        assert await reindex(app, owner) == 2
        assert await chunk_models(app) == {LOCAL: 2}
        assert (await search(client, "dairy cost"))[0]["mode"] == "semantic"

        fake_embed.up = False  # down again: local vectors stay, nothing is re-embedded
        assert await reindex(app, owner) == 0
        assert await chunk_models(app) == {LOCAL: 2}
        hits = await search(client, "молоко")
        assert hits[0]["source_id"] == note["id"]


async def test_a_failing_local_model_keeps_search_by_words(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory)
    async with logged_in_client(app) as client:
        note = (await remember(client, title="Молоко", content="Молоко: цена 90.")).json()
        await reindex(app, owner)
        fake_embed.fail = True  # healthy, but the query cannot be embedded
        hits = await search(client, "молоко")
        assert hits[0]["source_id"] == note["id"] and hits[0]["mode"] == "words"


async def test_queries_meet_only_chunks_of_the_same_model(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        fake_embed.up = False
        app.state.settings.embed_url = None  # first the provider builds the index
        note = (await remember(client, title="Молоко", content="Молоко: цена 90.")).json()
        await reindex(app, owner)
        provider_model = (await client.get("/api/v1/ai/settings")).json()["embedding_model"]
        assert await chunk_models(app) == {provider_model: 1}

        app.state.settings.embed_url = "http://embed:8300"  # then the local model arrives
        fake_embed.up = True
        hits = await search(client, "dairy cost")
        assert all(h["mode"] != "semantic" for h in hits)  # provider vectors are not compared
        assert fake_embed.batches == []  # … and the query was not even embedded

        assert await reindex(app, owner) == 1  # the model changed: re-embedded
        assert await chunk_models(app) == {LOCAL: 1}
        assert (await search(client, "dairy cost"))[0]["source_id"] == note["id"]

        # A chunk of the same tag but another size (a changed EMBED_DIMENSIONS) is skipped,
        # not compared (pgvector would refuse vectors of different sizes).
        async with app.state.db.sessionmaker() as db:
            chunk_id = (await db.execute(select(SearchChunk.id))).scalar_one()
            await db.execute(
                text("UPDATE search_chunks SET embedding = CAST(:v AS vector) WHERE id = :id"),
                {"v": "[0.5,0.5,0.5]", "id": chunk_id},
            )
            await db.commit()
        hits = await search(client, "dairy cost")
        assert all(h["mode"] != "semantic" for h in hits)


async def test_backfill_goes_a_batch_per_pass(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory, search_embed_chunks_per_pass=1)
    async with logged_in_client(app) as client:
        for i in range(3):
            await remember(client, title=f"Note {i}", content=f"Fact number {i}.")
        fake_embed.up = False
        assert await reindex(app, owner) == 3  # text first
        fake_embed.up = True
        assert [await reindex(app, owner) for _ in range(4)] == [1, 1, 1, 0]
        assert await chunk_models(app) == {LOCAL: 3}
        assert all(len(batch) == 1 for batch in fake_embed.batches)


async def test_switching_search_by_meaning_off_drops_local_vectors(
    app_factory: AppFactory, fake_embed: FakeEmbed
) -> None:
    app, owner = await owner_app(app_factory)
    async with logged_in_client(app) as client:
        await remember(client, title="Молоко", content="Молоко: цена 90.")
        await reindex(app, owner)
        await client.put(
            "/api/v1/ai/settings",
            json={"semantic_search": False},
            headers=await csrf_headers(client),
        )
        assert await reindex(app, owner) == 1
        assert await chunk_models(app) == {None: 1}
        info = (await client.get("/api/v1/ai/settings")).json()
        assert info["semantic_search"] is False
