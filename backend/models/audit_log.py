from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, UUIDPKMixin

AuditSource = Enum("user_command", "system", "undo", name="audit_source_enum")


class AuditLog(Base, UUIDPKMixin):
    """Append-only — never updated or deleted. Every mutation (create, edit,
    delete, undo) writes exactly one row here (ARCHITECTURE.md Flow C)."""

    __tablename__ = "audit_logs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    previous_value: Mapped[dict | None] = mapped_column(JSONB)
    new_value: Mapped[dict | None] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(AuditSource, nullable=False, default="user_command")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
