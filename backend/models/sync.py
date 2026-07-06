from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

SyncEntityType = Enum("transaction", "category", "merchant_mapping", name="sync_entity_type_enum")
SyncOperation = Enum("insert", "update", "delete", name="sync_operation_enum")
SyncStatus = Enum("pending", "processing", "done", "failed", "dead_letter", name="sync_status_enum")


class SyncOutbox(Base, UUIDPKMixin, TimestampMixin):
    """TDD §7 — Postgres always writes first; this is the queued intent the
    sheets_sync worker consumes."""

    __tablename__ = "sync_outbox"
    __table_args__ = (Index("idx_sync_outbox_status", "status", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    entity_type: Mapped[str] = mapped_column(SyncEntityType, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    operation: Mapped[str] = mapped_column(SyncOperation, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(SyncStatus, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String)


class SheetRowMap(Base, UUIDPKMixin, TimestampMixin):
    """TDD §7 "Sheet row identity" — row_number is a verified CACHE, not
    authoritative. The user can freely reorder their own sheet."""

    __tablename__ = "sheet_row_map"
    __table_args__ = (UniqueConstraint("user_id", "entity_type", "entity_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    entity_type: Mapped[str] = mapped_column(SyncEntityType, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    spreadsheet_id: Mapped[str] = mapped_column(String, nullable=False)
    sheet_tab_name: Mapped[str] = mapped_column(String, nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    last_verified_at: Mapped[datetime | None]
