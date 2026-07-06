from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Enum, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, UUIDPKMixin

AITaskType = Enum(
    "intent_classification", "extraction", "ocr_validation", "analytics_answer",
    name="ai_task_type_enum",
)
Channel = Enum("telegram", "whatsapp", name="channel_enum")
MessageDirection = Enum("inbound", "outbound", name="message_direction_enum")


class AIRequest(Base, UUIDPKMixin):
    """Per-call audit log — cost/latency tracking (TDD §11), distinct from the
    per-period `usage` rollup (SUBSCRIPTION_ARCHITECTURE.md §1)."""

    __tablename__ = "ai_requests"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    task_type: Mapped[str] = mapped_column(AITaskType, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ConversationHistory(Base, UUIDPKMixin):
    __tablename__ = "conversation_history"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    chat_id: Mapped[str] = mapped_column(String, nullable=False)
    channel: Mapped[str] = mapped_column(Channel, nullable=False)
    direction: Mapped[str] = mapped_column(MessageDirection, nullable=False)
    message_text: Mapped[str | None] = mapped_column(String)
    intent: Mapped[str | None] = mapped_column(String)
    related_transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
