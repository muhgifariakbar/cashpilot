from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.interfaces.repositories import OutboxRepository
from backend.models.sync import SheetRowMap, SyncOutbox


class SQLAlchemyOutboxRepository(OutboxRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(
        self, user_id: UUID, entity_type: str, entity_id: UUID, operation: str, payload: dict
    ) -> None:
        self._session.add(
            SyncOutbox(
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                operation=operation,
                payload=payload,
                status="pending",
            )
        )
        await self._session.flush()

    async def get_row_map(self, user_id: UUID, entity_type: str, entity_id: UUID) -> dict | None:
        stmt = select(SheetRowMap).where(
            SheetRowMap.user_id == user_id,
            SheetRowMap.entity_type == entity_type,
            SheetRowMap.entity_id == entity_id,
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        if model is None:
            return None
        return {
            "spreadsheet_id": model.spreadsheet_id,
            "sheet_tab_name": model.sheet_tab_name,
            "row_number": model.row_number,
            "last_verified_at": model.last_verified_at,
        }

    async def upsert_row_map(
        self,
        user_id: UUID,
        entity_type: str,
        entity_id: UUID,
        spreadsheet_id: str,
        sheet_tab_name: str,
        row_number: int,
    ) -> None:
        stmt = select(SheetRowMap).where(
            SheetRowMap.user_id == user_id,
            SheetRowMap.entity_type == entity_type,
            SheetRowMap.entity_id == entity_id,
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        if model is None:
            model = SheetRowMap(
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                spreadsheet_id=spreadsheet_id,
                sheet_tab_name=sheet_tab_name,
                row_number=row_number,
            )
            self._session.add(model)
        else:
            model.row_number = row_number
            model.sheet_tab_name = sheet_tab_name
        model.last_verified_at = datetime.utcnow()
        await self._session.flush()
