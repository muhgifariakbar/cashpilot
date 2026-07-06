from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

GoogleConnectionStatus = Enum("active", "revoked", name="google_connection_status_enum")
ApiKeyStatus = Enum("active", "revoked", name="api_key_status_enum")


class OAuthToken(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "oauth_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String, nullable=False, default="google")
    access_token_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    refresh_token_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    scope: Mapped[str | None] = mapped_column(String)
    expires_at: Mapped[datetime | None]


class GoogleConnection(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "google_connections"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    google_account_email: Mapped[str] = mapped_column(String, nullable=False)
    spreadsheet_id: Mapped[str] = mapped_column(String, nullable=False)
    drive_folder_id: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(GoogleConnectionStatus, nullable=False, default="active")


class APIKey(Base, UUIDPKMixin):
    """Phase 8 addendum (AUTHENTICATION.md §7) — additive, Business-tier auth."""

    __tablename__ = "api_keys"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    key_hash: Mapped[str] = mapped_column(String, nullable=False)
    key_prefix: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(ApiKeyStatus, nullable=False, default="active")
    last_used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]
