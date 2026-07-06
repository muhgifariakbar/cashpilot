from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from enum import Enum
from uuid import UUID


class OCRStatus(str, Enum):
    PENDING_CONFIRMATION = "pending_confirmation"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


@dataclass
class ReceiptLineItem:
    description: str
    price: Decimal
    quantity: Decimal = Decimal("1")


@dataclass
class StructuredReceipt:
    """The one normalized shape every OCR provider (or vision-LLM fallback)
    converges to — OCR_PIPELINE.md §4. Downstream code never checks which
    provider produced it."""

    merchant_name: str | None
    currency: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    service_charge: Decimal | None
    total: Decimal | None
    transaction_date: date | None
    transaction_time: time | None
    payment_method: str | None
    line_items: list[ReceiptLineItem] = field(default_factory=list)


@dataclass
class OCRResult:
    id: UUID
    user_id: UUID
    receipt_url: str
    provider: str
    structured: StructuredReceipt
    confidence: Decimal
    status: OCRStatus = OCRStatus.PENDING_CONFIRMATION
