"""Issue #42: with ALLOW_PAID_API_KEYS=false only sign-in, free and local providers work."""

from __future__ import annotations

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.models.provider import ModelConfig, Provider
from app.providers.gateway import PaidKeysDisabled
from app.providers.registry import available_kinds, env_api_key, is_paid
from tests.conftest import AppFactory, csrf_headers, logged_in_client, make_settings
from tests.test_chat_memory import make_owner


def test_what_counts_as_paid() -> None:
    assert is_paid("anthropic", None)
    assert is_paid("openai", None)  # the official API
    assert is_paid("openai", "https://api.openai.com/v1")
    assert not is_paid("openai", "https://api.groq.com/openai/v1")  # a free platform
    openrouter = "https://openrouter.ai/api/v1"
    assert not is_paid("openai", openrouter, "qwen/qwen3-coder:free")
    assert is_paid("openai", openrouter, "openai/gpt-5")  # not on its free list
    assert not is_paid("openai", "http://host.docker.internal:11434/v1")  # local Ollama
    assert not is_paid("openai", "http://192.168.1.20:8000/v1")
    assert not is_paid("openai", "http://100.77.167.2:11434/v1")  # the Mac, over Tailscale
    assert not is_paid("openai", "http://macbook.tail1234.ts.net:11434/v1")
    assert is_paid("openai", "http://100.128.0.1/v1")  # just past the Tailscale range
    assert not is_paid("codex", None)
    assert not is_paid("claude_code", None)


def test_switch_hides_kinds_and_ignores_env_keys() -> None:
    off = make_settings(allow_paid_api_keys=False, anthropic_api_key=SecretStr("sk-ant-x"))
    assert "anthropic" not in available_kinds(off)
    assert env_api_key("anthropic", off) is None
    on = make_settings(anthropic_api_key=SecretStr("sk-ant-x"))
    assert env_api_key("anthropic", on) == "sk-ant-x"


async def test_paid_providers_cannot_be_added_enabled_or_called(app_factory: AppFactory) -> None:
    app = await app_factory(allow_paid_api_keys=False)
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        h = await csrf_headers(client)
        assert (await client.get("/api/v1/providers/policy")).json() == {"paid_api_keys": False}
        paid = await client.post(
            "/api/v1/providers",
            json={"kind": "openai", "name": "OpenAI", "api_key": "sk-test-123"},
            headers=h,
        )
        assert paid.status_code == 409 and paid.json()["error"]["code"] == "paid_keys_disabled"
        free = await client.post(
            "/api/v1/providers",
            json={
                "kind": "openai",
                "name": "Groq",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key": "gsk-test-123",
            },
            headers=h,
        )
        assert free.status_code == 201, free.text

    # A paid provider saved earlier (before the switch) cannot be turned on or used.
    async with app.state.db.sessionmaker() as db:
        old = Provider(user_id=user.id, kind="anthropic", name="claude", enabled=False)
        db.add(old)
        await db.flush()
        db.add(ModelConfig(user_id=user.id, provider_id=old.id, model="claude-opus-5-5"))
        await db.commit()
        old_id = old.id
    async with logged_in_client(app) as client:
        resp = await client.patch(
            f"/api/v1/providers/{old_id}",
            json={"enabled": True},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 409
    async with app.state.db.sessionmaker() as db:
        config = (
            await db.execute(select(ModelConfig).where(ModelConfig.provider_id == old_id))
        ).scalar_one()
        await db.refresh(config, ["provider"])
        with pytest.raises(PaidKeysDisabled):
            app.state.gateway.target_for(config)


async def test_a_paid_model_on_a_free_platform_is_a_paid_key(app_factory: AppFactory) -> None:
    """OpenRouter bills its non-«:free» models: added by hand, one passed as free and went past
    the switch (and the limit, priced $0)."""
    app = await app_factory(allow_paid_api_keys=False)
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        h = await csrf_headers(client)
        provider = await client.post(
            "/api/v1/providers",
            json={
                "kind": "openai",
                "name": "OpenRouter",
                "base_url": "https://openrouter.ai/api/v1",
                "api_key": "sk-or-test-123",
            },
            headers=h,
        )
        assert provider.status_code == 201, provider.text
        pid = provider.json()["id"]
        free = await client.post(
            "/api/v1/models", json={"provider_id": pid, "model": "qwen/qwen3-coder:free"}, headers=h
        )
        assert free.status_code == 201, free.text
        paid = await client.post(
            "/api/v1/models", json={"provider_id": pid, "model": "openai/gpt-5"}, headers=h
        )
        assert paid.status_code == 409 and paid.json()["error"]["code"] == "paid_keys_disabled"

    # One added while paid keys were allowed cannot be called once they are off.
    async with app.state.db.sessionmaker() as db:
        db.add(ModelConfig(user_id=user.id, provider_id=pid, model="openai/gpt-5"))
        await db.commit()
        config = (
            await db.execute(select(ModelConfig).where(ModelConfig.model == "openai/gpt-5"))
        ).scalar_one()
        await db.refresh(config, ["provider"])
        with pytest.raises(PaidKeysDisabled):
            app.state.gateway.target_for(config)
