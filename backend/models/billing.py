from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, Enum, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

PlanCode = Enum("free", "pro", "business", name="plan_code_enum")
SubscriptionStatus = Enum("active", "canceled", "past_due", name="subscription_status_enum")


class Plan(Base, UUIDPKMixin):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(PlanCode, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    monthly_transaction_limit: Mapped[int | None] = mapped_column(Integer)
    features: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    price_usd_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Subscription(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "subscriptions"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"), nullable=False)
    status: Mapped[str] = mapped_column(SubscriptionStatus, nullable=False, default="active")
    current_period_start: Mapped[datetime] = mapped_column(server_default=func.now())
    current_period_end: Mapped[datetime | None]


class Usage(Base, UUIDPKMixin, TimestampMixin):
    """SUBSCRIPTION_ARCHITECTURE.md §1 — a per-period rollup, distinct from the
    per-call ai_requests audit log."""

    __tablename__ = "usage"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    transaction_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
