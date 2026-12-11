from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BudgetOut(BaseModel):
    monthly_limit_usd: Decimal | None
    warn_percent: int
    hard_stop: bool
    percent: float | None
    timezone: str = Field("UTC", description="The month starts at midnight on the 1st here.")
    chosen: bool = Field(
        True, description="False: never saved; the install's default limit (stop) applies."
    )


class BudgetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monthly_limit_usd: Decimal | None = Field(default=None, ge=0, le=1_000_000, decimal_places=2)
    warn_percent: int = Field(default=80, ge=10, le=99)
    hard_stop: bool = False
    timezone: str = Field(default="UTC", max_length=64, description="e.g. Asia/Almaty")

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown time zone") from None
        return value


class AgentCost(BaseModel):
    """One budget holder: an agent with its subagents' calls, or the chat."""

    agent_id: uuid.UUID | None
    name: str
    source: str
    cost_usd: Decimal
    input_tokens: int
    output_tokens: int
    calls: int
    subagents_cost_usd: Decimal = Field(description="Part of cost_usd spent by its subagents.")
    monthly_budget_usd: Decimal | None = Field(description="The agent's own limit (today's).")
    percent: float | None = Field(description="Of the agent's limit; current month only.")


class ModelCost(BaseModel):
    provider_kind: str | None
    model: str
    cost_usd: Decimal
    input_tokens: int
    output_tokens: int
    calls: int
    unpriced_calls: int


class DayCost(BaseModel):
    day: date
    cost_usd: Decimal
    tokens: int


class CostSummary(BaseModel):
    month: str
    spent_usd: Decimal = Field(description="What counts against the limit (live + estimate).")
    backfill_usd: Decimal = Field(
        Decimal(0), description="Old calls priced later (reprice-usage): shown, not counted."
    )
    estimated_usd: Decimal = Field(
        Decimal(0), description="Part of spent_usd estimated for answers cut off mid-way."
    )
    timezone: str = "UTC"
    resets_at: datetime | None = Field(None, description="When the month (and the limit) renews")
    input_tokens: int
    output_tokens: int
    calls: int
    unpriced_calls: int
    budget: BudgetOut
    paid_provider: bool = Field(
        False, description="A provider billed per call (paid API key) is enabled."
    )
    agent_warn_percent: int = Field(description="Warning threshold of per-agent budgets.")
    by_agent: list[AgentCost]
    by_model: list[ModelCost]
    by_day: list[DayCost]
