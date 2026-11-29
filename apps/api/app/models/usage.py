from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKey


class UsageRecord(UUIDPrimaryKey, Base):
    """One model call: who used which model, how many tokens, and the approximate cost
    (owner prices, else the built-in list — ``providers/pricing.py``; NULL = unknown).
    Append-only ledger behind Settings → Costs and the monthly budget."""

    __tablename__ = "usage_records"
    __table_args__ = (
        Index("ix_usage_records_user_created", "user_id", "created_at"),
        Index("ix_usage_records_budget_agent_created", "budget_agent_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(16))  # chat | agent | orchestrator
    agent_id: Mapped[uuid.UUID | None]
    agent_name: Mapped[str | None] = mapped_column(String(100))  # snapshot for history
    # Whose monthly budget the call counts against: the agent itself, or for a subagent
    # the nearest persistent agent / Orchestrator above it. NULL for chat.
    budget_agent_id: Mapped[uuid.UUID | None]
    task_id: Mapped[uuid.UUID | None]
    run_id: Mapped[uuid.UUID | None]
    conversation_id: Mapped[uuid.UUID | None]
    model_config_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL")
    )
    provider_kind: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))
    input_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    # Prompt-cache tokens (Anthropic reports them apart from input_tokens).
    cache_write_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    cache_read_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6))
    # Where the cost comes from: ``live`` (priced when the call happened), ``estimate`` (the
    # call was cut off before the provider reported usage: estimated from the text) or
    # ``backfill`` (priced later by ``reprice-usage``). Budgets count live and estimate only —
    # money already spent before a limit existed must not stop moloko today.
    cost_basis: Mapped[str] = mapped_column(String(16), default="live", server_default="live")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
