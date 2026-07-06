from __future__ import annotations

import uuid
from datetime import date, time
from decimal import Decimal

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Index, Numeric, String, Time, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

TransactionType = Enum("expense", "income", "transfer", "refund", name="transaction_type_enum")
TransactionSource = Enum(
    "text", "receipt_image", "receipt_pdf", "voice", "manual", name="transaction_source_enum"
)
# DATABASE.md Decision C: pending_confirmation -> active -> voided, all in place.
# No deleted_at on this table — status is the sole removal/lifecycle flag.
TransactionStatus = Enum(
    "pending_confirmation", "active", "voided", name="transaction_status_enum"
)


class Transaction(Base, UUIDPKMixin, TimestampMixin):
    """Unified expense/income/transfer/refund table (DATABASE.md Decision A)."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("idx_transactions_user_date", "user_id", "transaction_date"),
        Index("idx_transactions_user_merchant", "user_id", "merchant_id"),
        Index("idx_transactions_user_category", "user_id", "category_id"),
        Index("idx_transactions_active", "user_id", postgresql_where=text("status = 'active'")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    transaction_type: Mapped[str] = mapped_column(TransactionType, nullable=False)
    amount_original: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency_original: Mapped[str] = mapped_column(String(3), nullable=False)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False, default=Decimal("1"))
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    amount_base: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("merchants.id"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))
    subcategory: Mapped[str | None] = mapped_column(String)
    payment_method: Mapped[str | None] = mapped_column(String)
    account: Mapped[str | None] = mapped_column(String)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    transaction_time: Mapped[time | None] = mapped_column(Time)
    notes: Mapped[str | None] = mapped_column(String)
    receipt_url: Mapped[str | None] = mapped_column(String)
    ocr_result_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ocr_results.id"))
    source: Mapped[str] = mapped_column(TransactionSource, nullable=False, default="text")
    location: Mapped[str | None] = mapped_column(String)
    country: Mapped[str | None] = mapped_column(String)
    city: Mapped[str | None] = mapped_column(String)
    is_split_bill: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_bill_total: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    related_transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    # EXPENSE_PROCESSING.md §1: written at extraction time, before confirmation —
    # this is what makes a Redis TTL expiry a delayed nudge, never data loss.
    status: Mapped[str] = mapped_column(TransactionStatus, nullable=False, default="pending_confirmation")
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
