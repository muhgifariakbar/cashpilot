from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

MerchantMappingSource = Enum("user_correction", "ai_suggested", name="merchant_mapping_source_enum")


class Merchant(Base, UUIDPKMixin):
    """Global normalization dictionary (EXPENSE_PROCESSING.md §3) — the unique
    constraint on normalized_name is the upsert target that makes concurrent
    first-sighting of a merchant race-safe."""

    __tablename__ = "merchants"

    normalized_name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list)
    created_at: Mapped[datetime]


class MerchantMapping(Base, UUIDPKMixin, TimestampMixin):
    """Per-user (PRD §8) — user_correction always outranks ai_suggested."""

    __tablename__ = "merchant_mappings"
    __table_args__ = (UniqueConstraint("user_id", "merchant_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id"), nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"), nullable=False)
    subcategory: Mapped[str | None] = mapped_column(String)
    source: Mapped[str] = mapped_column(MerchantMappingSource, nullable=False, default="ai_suggested")
