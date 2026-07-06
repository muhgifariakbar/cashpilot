from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from uuid import UUID


class TransactionType(str, Enum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"
    REFUND = "refund"


class TransactionSource(str, Enum):
    TEXT = "text"
    RECEIPT_IMAGE = "receipt_image"
    RECEIPT_PDF = "receipt_pdf"
    VOICE = "voice"
    MANUAL = "manual"


class TransactionStatus(str, Enum):
    PENDING_CONFIRMATION = "pending_confirmation"
    ACTIVE = "active"
    VOIDED = "voided"


@dataclass
class Transaction:
    """Mirrors DATABASE.md `transactions` exactly. See EXPENSE_PROCESSING.md §1
    for the pending_confirmation -> active/voided lifecycle."""

    id: UUID
    user_id: UUID
    transaction_type: TransactionType
    amount_original: Decimal
    currency_original: str
    fx_rate: Decimal
    base_currency: str
    amount_base: Decimal
    status: TransactionStatus
    transaction_date: date
    source: TransactionSource
    merchant_id: UUID | None = None
    category_id: UUID | None = None
    subcategory: str | None = None
    payment_method: str | None = None
    account: str | None = None
    transaction_time: time | None = None
    notes: str | None = None
    receipt_url: str | None = None
    ocr_result_id: UUID | None = None
    location: str | None = None
    country: str | None = None
    city: str | None = None
    is_split_bill: bool = False
    original_bill_total: Decimal | None = None
    related_transaction_id: UUID | None = None
    confidence: Decimal | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def is_active(self) -> bool:
        return self.status is TransactionStatus.ACTIVE

    def needs_confirmation(self) -> bool:
        return self.status is TransactionStatus.PENDING_CONFIRMATION

    def counts_toward_spend(self) -> bool:
        """ANALYTICS.md §2: transfers are money movement, not spend."""
        return self.is_active() and self.transaction_type != TransactionType.TRANSFER
