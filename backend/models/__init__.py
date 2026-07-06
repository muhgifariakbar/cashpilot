"""Importing this package registers every table on Base.metadata — required by
Alembic autogenerate and by anything that calls Base.metadata.create_all."""

from backend.models.ai import AIRequest, ConversationHistory
from backend.models.audit_log import AuditLog
from backend.models.auth import APIKey, GoogleConnection, OAuthToken
from backend.models.base import Base
from backend.models.billing import Plan, Subscription, Usage
from backend.models.category import Category, CategoryMapping
from backend.models.exchange_rate import ExchangeRate
from backend.models.merchant import Merchant, MerchantMapping
from backend.models.ocr import OCRResult
from backend.models.sync import SheetRowMap, SyncOutbox
from backend.models.transaction import Transaction
from backend.models.user import Organization, User
from backend.models.webhook_event import WebhookEvent

__all__ = [
    "Base",
    "AIRequest",
    "ConversationHistory",
    "AuditLog",
    "APIKey",
    "GoogleConnection",
    "OAuthToken",
    "Plan",
    "Subscription",
    "Usage",
    "Category",
    "CategoryMapping",
    "ExchangeRate",
    "Merchant",
    "MerchantMapping",
    "OCRResult",
    "SheetRowMap",
    "SyncOutbox",
    "Transaction",
    "Organization",
    "User",
    "WebhookEvent",
]
