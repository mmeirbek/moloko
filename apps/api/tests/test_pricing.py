"""Model prices: owner price → built-in list → free → unknown; cache tokens; the unpriced guard."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.providers.anthropic_provider import _kwargs, _usage
from app.providers.base import ChatMessage, ChatRequest, Usage
from app.providers.gateway import ModelTarget, estimate_cost
from app.providers.pricing import (
    FREE,
    Price,
    catalog_price,
    cost_of,
    load_catalog,
    parse_catalog,
    price_for,
)

CATALOG = load_catalog()


def _price(
    kind: str,
    model: str,
    base_url: str | None = None,
    owner: tuple[Decimal | None, Decimal | None] = (None, None),
) -> Price | None:
    return price_for(
        provider_kind=kind,
        model=model,
        base_url=base_url,
        input_price_per_mtok=owner[0],
        output_price_per_mtok=owner[1],
        catalog=CATALOG,
    )


def test_built_in_list_has_the_current_claude_models() -> None:
    opus = _price("anthropic", "claude-opus-5-5")
    assert opus is not None and opus.source == "catalog"
    assert (opus.input, opus.output, opus.cache_read) == (Decimal(4), Decimal(20), Decimal("0.2"))
    assert opus.cache_write == Decimal(4) * Decimal("1.25")
    # A dated id matches its undated key.
    assert catalog_price(CATALOG, "anthropic", "claude-haiku-4-5-20251001") is not None


def test_owner_price_wins_over_the_list() -> None:
    p = _price("anthropic", "claude-opus-5-5", owner=(Decimal(1), Decimal(2)))
    assert p is not None and p.source == "owner" and p.input == Decimal(1)


def test_free_kinds_and_free_platforms_cost_nothing() -> None:
    assert _price("codex", "gpt-6-sol") == FREE
    assert _price("claude_code", "sonnet") == FREE
    assert _price("openai", "llama-3.3-70b", base_url="https://api.groq.com/openai/v1") == FREE
    openrouter = "https://openrouter.ai/api/v1"
    assert _price("openai", "meta-llama/llama-3.3-70b-instruct:free", base_url=openrouter) == FREE


def test_a_paid_model_on_a_free_platform_is_not_free() -> None:
    """OpenRouter bills its non-«:free» models: added by hand, they were counted $0."""
    assert (
        _price("openai", "anthropic/claude-opus-5", base_url="https://openrouter.ai/api/v1") is None
    )
    gemini = "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert _price("openai", "models/gemini-3-flash", base_url=gemini) == FREE
    assert _price("openai", "imagen-4", base_url=gemini) is None


def test_unknown_paid_model_has_no_price() -> None:
    assert _price("openai", "gpt-9-unlisted", base_url=None) is None
    # A dated snapshot is not its alias: some cost more (gpt-4o-2024-05-13).
    assert _price("openai", "gpt-4o-2024-05-13") is None


def test_openai_chat_models_are_listed() -> None:
    p = _price("openai", "gpt-5.4")
    assert p is not None and (p.input, p.output, p.cache_read) == (
        Decimal("2.5"),
        Decimal(15),
        Decimal("0.25"),
    )
    assert _price("anthropic", "claude-unknown-9") is None


def test_the_november_bill_is_counted_now() -> None:
    """The rows from the owner's server that showed no cost (2026-11-02…03)."""
    opus = cost_of(
        _price("anthropic", "claude-opus-5-5"), input_tokens=24_700_097, output_tokens=790_174
    )
    sonnet = cost_of(
        _price("anthropic", "claude-sonnet-5"), input_tokens=6_078_157, output_tokens=183_875
    )
    assert opus is not None and sonnet is not None
    assert Decimal(125) < opus + sonnet < Decimal(135)


def test_cache_tokens_are_priced_apart() -> None:
    price = Price.of(Decimal(4), Decimal(20), source="catalog", cache_read=Decimal("0.2"))
    cost = cost_of(
        price,
        input_tokens=1_000,
        output_tokens=0,
        cache_write_tokens=1_000_000,
        cache_read_tokens=1_000_000,
    )
    assert cost == Decimal("0.004") + Decimal(5) + Decimal("0.2")


def test_estimate_cost_uses_the_list_without_owner_prices() -> None:
    target = ModelTarget(
        model_config_id=uuid.uuid4(),
        provider_id=uuid.uuid4(),
        provider_kind="anthropic",
        provider_name="Anthropic",
        model="claude-sonnet-5-5",
        base_url=None,
        input_price_per_mtok=None,
        output_price_per_mtok=None,
        params={},
    )
    assert estimate_cost(target, Usage(1_000_000, 100_000)) == Decimal(3)


def test_catalog_rejects_a_price_without_output() -> None:
    with pytest.raises(ValueError):
        parse_catalog({"providers": {"anthropic": {"x": {"input": 1}}}})


def test_anthropic_requests_use_the_prompt_cache_and_report_cache_tokens() -> None:
    req = ChatRequest(model="claude-opus-5-5", messages=(ChatMessage(role="user", content="hi"),))
    assert _kwargs(req)["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in _kwargs(req, prompt_cache=False)
    u = _usage(
        SimpleNamespace(
            input_tokens=10,
            output_tokens=5,
            cache_creation_input_tokens=100,
            cache_read_input_tokens=1000,
        )
    )
    assert (u.cache_write_tokens, u.cache_read_tokens) == (100, 1000)
