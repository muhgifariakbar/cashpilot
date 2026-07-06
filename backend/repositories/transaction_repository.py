from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities.transaction import (
    Transaction,
    TransactionSource,
    TransactionStatus,
    TransactionType,
)
from backend.domain.interfaces.repositories import TransactionRepository
from backend.models.transaction import Transaction as TransactionModel


def _to_entity(model: TransactionModel) -> Transaction:
    return Transaction(
        id=model.id,
        user_id=model.user_id,
        transaction_type=TransactionType(model.transaction_type),
        amount_original=model.amount_original,
        currency_original=model.currency_original,
        fx_rate=model.fx_rate,
        base_currency=model.base_currency,
        amount_base=model.amount_base,
        status=TransactionStatus(model.status),
        transaction_date=model.transaction_date,
        source=TransactionSource(model.source),
        merchant_id=model.merchant_id,
        category_id=model.category_id,
        subcategory=model.subcategory,
        payment_method=model.payment_method,
        account=model.account,
        transaction_time=model.transaction_time,
        notes=model.notes,
        receipt_url=model.receipt_url,
        ocr_result_id=model.ocr_result_id,
        location=model.location,
        country=model.country,
        city=model.city,
        is_split_bill=model.is_split_bill,
        original_bill_total=model.original_bill_total,
        related_transaction_id=model.related_transaction_id,
        confidence=model.confidence,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _apply_entity(model: TransactionModel, entity: Transaction) -> None:
    model.user_id = entity.user_id
    model.transaction_type = entity.transaction_type.value
    model.amount_original = entity.amount_original
    model.currency_original = entity.currency_original
    model.fx_rate = entity.fx_rate
    model.base_currency = entity.base_currency
    model.amount_base = entity.amount_base
    model.status = entity.status.value
    model.transaction_date = entity.transaction_date
    model.source = entity.source.value
    model.merchant_id = entity.merchant_id
    model.category_id = entity.category_id
    model.subcategory = entity.subcategory
    model.payment_method = entity.payment_method
    model.account = entity.account
    model.transaction_time = entity.transaction_time
    model.notes = entity.notes
    model.receipt_url = entity.receipt_url
    model.ocr_result_id = entity.ocr_result_id
    model.location = entity.location
    model.country = entity.country
    model.city = entity.city
    model.is_split_bill = entity.is_split_bill
    model.original_bill_total = entity.original_bill_total
    model.related_transaction_id = entity.related_transaction_id
    model.confidence = entity.confidence


class SQLAlchemyTransactionRepository(TransactionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, transaction_id: UUID) -> Transaction | None:
        model = await self._session.get(TransactionModel, transaction_id)
        return _to_entity(model) if model else None

    async def add(self, transaction: Transaction) -> Transaction:
        model = TransactionModel(id=transaction.id)
        _apply_entity(model, transaction)
        self._session.add(model)
        await self._session.flush()
        return _to_entity(model)

    async def update(self, transaction: Transaction) -> Transaction:
        model = await self._session.get(TransactionModel, transaction.id)
        if model is None:
            raise ValueError(f"transaction {transaction.id} not found")
        _apply_entity(model, transaction)
        await self._session.flush()
        return _to_entity(model)

    async def find_recent_by_category(
        self, user_id: UUID, category_id: UUID, start: date, end: date
    ) -> list[Transaction]:
        stmt = (
            select(TransactionModel)
            .where(
                TransactionModel.user_id == user_id,
                TransactionModel.category_id == category_id,
                TransactionModel.transaction_date >= start,
                TransactionModel.transaction_date <= end,
                TransactionModel.status == "active",
            )
            .order_by(TransactionModel.transaction_date.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_entity(m) for m in result.scalars().all()]

    async def find_possible_duplicate(
        self,
        user_id: UUID,
        amount_original: Decimal,
        merchant_id: UUID | None,
        within_minutes: int,
    ) -> Transaction | None:
        """EXPENSE_PROCESSING.md §2 — a heuristic nudge, never a hard block."""
        cutoff = datetime.utcnow() - timedelta(minutes=within_minutes)
        stmt = (
            select(TransactionModel)
            .where(
                TransactionModel.user_id == user_id,
                TransactionModel.amount_original == amount_original,
                TransactionModel.merchant_id == merchant_id,
                TransactionModel.status == "active",
                TransactionModel.created_at >= cutoff,
            )
            .order_by(TransactionModel.created_at.desc())
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _to_entity(model) if model else None

    async def most_recent_active(self, user_id: UUID) -> Transaction | None:
        stmt = (
            select(TransactionModel)
            .where(TransactionModel.user_id == user_id, TransactionModel.status == "active")
            .order_by(TransactionModel.created_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _to_entity(model) if model else None
