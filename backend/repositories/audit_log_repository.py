from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.interfaces.repositories import AuditLogRepository
from backend.models.audit_log import AuditLog


class SQLAlchemyAuditLogRepository(AuditLogRepository):
    """Append-only — no update()/delete() method exists here on purpose."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        user_id: UUID,
        entity_type: str,
        entity_id: UUID,
        action: str,
        previous_value: dict | None,
        new_value: dict | None,
        source: str = "user_command",
    ) -> None:
        self._session.add(
            AuditLog(
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                previous_value=previous_value,
                new_value=new_value,
                source=source,
            )
        )
        await self._session.flush()

    async def most_recent(self, user_id: UUID) -> dict | None:
        stmt = (
            select(AuditLog)
            .where(AuditLog.user_id == user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        if model is None:
            return None
        return {
            "entity_type": model.entity_type,
            "entity_id": model.entity_id,
            "action": model.action,
            "previous_value": model.previous_value,
            "new_value": model.new_value,
            "source": model.source,
            "created_at": model.created_at,
        }
