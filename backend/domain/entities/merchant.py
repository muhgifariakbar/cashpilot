from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import UUID


class MerchantMappingSource(str, Enum):
    USER_CORRECTION = "user_correction"
    AI_SUGGESTED = "ai_suggested"


@dataclass
class Merchant:
    """Global normalization dictionary — no category here (EXPENSE_PROCESSING.md
    §3). `normalized_name` is a unique upsert target."""

    id: UUID
    normalized_name: str
    aliases: list[str] = field(default_factory=list)
    created_at: datetime | None = None


@dataclass
class MerchantMapping:
    """Per-user learned category for a merchant (PRD §8). A `user_correction`
    mapping is never overridden by a fresh AI suggestion."""

    id: UUID
    user_id: UUID
    merchant_id: UUID
    category_id: UUID
    source: MerchantMappingSource
    subcategory: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def is_user_confirmed(self) -> bool:
        return self.source is MerchantMappingSource.USER_CORRECTION
