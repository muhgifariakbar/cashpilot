from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin


class Organization(Base, UUIDPKMixin):
    """Minimal Future/Business-tier scaffolding (DATABASE.md). owner_user_id's FK
    is added with use_alter since it and users.organization_id form a cycle —
    mirrors schema.sql's ALTER TABLE-after-both-exist approach."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String, nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", use_alter=True, name="fk_organizations_owner")
    )
    created_at: Mapped[datetime]


class User(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "users"

    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    whatsapp_phone_number: Mapped[str | None] = mapped_column(String, unique=True)
    email: Mapped[str | None] = mapped_column(CITEXT, unique=True)
    display_name: Mapped[str | None] = mapped_column(String)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    locale: Mapped[str | None] = mapped_column(String)
    timezone: Mapped[str | None] = mapped_column(String)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    deleted_at: Mapped[datetime | None]
