"""What a model call costs (owner, 2026-11-30: the costs page showed nothing while ~$140 went
to Anthropic, because no model had a price entered).

Where a price comes from, first match wins:

1. the owner's own prices on the model (Settings → Models), input and output;
2. the built-in list (``prices.json``, or the file in ``PRICE_CATALOG_PATH``) by provider
   kind and model id — a dated id (``claude-haiku-4-5-20251001``) matches its undated key;
3. free: Codex with the ChatGPT sign-in and the local speech model (the plan's own limits),
   the offline mock, and the free platforms of ``free_catalog`` (only their free models);
4. otherwise unknown (``None``): the call is counted as unpriced, and with "stop at the
   limit" on, a paid provider's unpriced model is refused before the call
   (``services.usage.ensure_within_budget``).

Prompt-cache tokens are priced separately: Anthropic reports them apart from
``input_tokens`` (cache writes cost more than plain input, cache reads far less).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.providers import free_catalog

BUILTIN_CATALOG = Path(__file__).with_name("prices.json")
MILLION = Decimal(1_000_000)
# Defaults when the list gives no cache prices (Anthropic's 5-minute cache).
CACHE_WRITE_FACTOR = Decimal("1.25")
CACHE_READ_FACTOR = Decimal("0.1")
_DATE_SUFFIX = re.compile(r"-\d{8}$")


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_read: Decimal
    source: str  # owner | catalog | free

    @classmethod
    def of(
        cls,
        input_: Decimal,
        output: Decimal,
        *,
        source: str,
        cache_write: Decimal | None = None,
        cache_read: Decimal | None = None,
    ) -> Price:
        return cls(
            input=input_,
            output=output,
            cache_write=cache_write if cache_write is not None else input_ * CACHE_WRITE_FACTOR,
            cache_read=cache_read if cache_read is not None else input_ * CACHE_READ_FACTOR,
            source=source,
        )


FREE = Price(Decimal(0), Decimal(0), Decimal(0), Decimal(0), source="free")


@dataclass(frozen=True)
class Catalog:
    checked: str | None
    prices: dict[str, dict[str, Price]]  # provider kind → model id → price
    free_kinds: frozenset[str]


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def parse_catalog(data: dict[str, Any]) -> Catalog:
    prices: dict[str, dict[str, Price]] = {}
    for kind, models in (data.get("providers") or {}).items():
        table: dict[str, Price] = {}
        for model_id, p in models.items():
            input_, output = _dec(p.get("input")), _dec(p.get("output"))
            if input_ is None or output is None or input_ < 0 or output < 0:
                raise ValueError(f"price catalog: {kind}/{model_id} needs input and output ≥ 0")
            table[model_id] = Price.of(
                input_,
                output,
                source="catalog",
                cache_write=_dec(p.get("cache_write")),
                cache_read=_dec(p.get("cache_read")),
            )
        prices[kind] = table
    return Catalog(
        checked=data.get("checked"),
        prices=prices,
        free_kinds=frozenset(data.get("free_provider_kinds") or ()),
    )


@lru_cache(maxsize=4)
def load_catalog(path: str | None = None) -> Catalog:
    file = Path(path) if path else BUILTIN_CATALOG
    return parse_catalog(json.loads(file.read_text(encoding="utf-8")))


def catalog_price(catalog: Catalog, provider_kind: str, model: str) -> Price | None:
    table = catalog.prices.get(provider_kind)
    if not table:
        return None
    return table.get(model) or table.get(_DATE_SUFFIX.sub("", model))


def price_for(
    *,
    provider_kind: str,
    model: str,
    base_url: str | None,
    input_price_per_mtok: Decimal | None,
    output_price_per_mtok: Decimal | None,
    catalog: Catalog,
) -> Price | None:
    if input_price_per_mtok is not None and output_price_per_mtok is not None:
        return Price.of(input_price_per_mtok, output_price_per_mtok, source="owner")
    found = catalog_price(catalog, provider_kind, model)
    if found is not None:
        return found
    if provider_kind in catalog.free_kinds:
        return FREE
    if provider_kind == "openai" and free_catalog.preset_for(base_url) is not None:
        return FREE
    return None


def cost_of(
    price: Price | None,
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    cache_write_tokens: int | None = None,
    cache_read_tokens: int | None = None,
) -> Decimal | None:
    if price is None or input_tokens is None or output_tokens is None:
        return None
    total = (
        Decimal(input_tokens) * price.input
        + Decimal(output_tokens) * price.output
        + Decimal(cache_write_tokens or 0) * price.cache_write
        + Decimal(cache_read_tokens or 0) * price.cache_read
    ) / MILLION
    return total.quantize(Decimal("0.000001"))
