from __future__ import annotations

from datetime import datetime

from sqlalchemy import Enum, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.ai import Channel
from backend.models.base import Base, UUIDPKMixin

WebhookStatus = Enum("received", "processed", "duplicate", "failed", name="webhook_status_enum")


class WebhookEvent(Base, UUIDPKMixin):
    """Durable dedup, backs the Redis fast-path (ARCHITECTURE.md §2). Keyed by
    (channel, external_update_id) — Telegram's update_id or WhatsApp's
    messages[].id."""

    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("channel", "external_update_id"),)

    channel: Mapped[str] = mapped_column(Channel, nullable=False)
    external_update_id: Mapped[str] = mapped_column(nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(WebhookStatus, nullable=False, default="received")
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    processed_at: Mapped[datetime | None]
