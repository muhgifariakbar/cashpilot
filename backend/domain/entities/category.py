from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Category:
    """Mirrors DATABASE.md `categories`. `user_id is None` means a system default,
    available to every user (DATABASE.md §2)."""

    id: UUID
    name: str
    user_id: UUID | None = None
    parent_category_id: UUID | None = None
    is_system_default: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def is_deleted(self) -> bool:
        return self.deleted_at is not None
