from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class User:
    """Mirrors DATABASE.md `users`. Created minimally on first chat contact
    (AUTHENTICATION.md §2) — google_connection may not exist yet."""

    id: UUID
    base_currency: str
    telegram_user_id: int | None = None
    whatsapp_phone_number: str | None = None
    email: str | None = None
    display_name: str | None = None
    locale: str | None = None
    timezone: str = "UTC"
    plan_id: UUID | None = None
    organization_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
