from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities.user import User
from backend.domain.interfaces.repositories import UserRepository
from backend.models.user import User as UserModel


def _to_entity(model: UserModel) -> User:
    return User(
        id=model.id,
        base_currency=model.base_currency,
        telegram_user_id=model.telegram_user_id,
        whatsapp_phone_number=model.whatsapp_phone_number,
        email=model.email,
        display_name=model.display_name,
        locale=model.locale,
        timezone=model.timezone or "UTC",
        plan_id=model.plan_id,
        organization_id=model.organization_id,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SQLAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return _to_entity(model) if model else None

    async def get_by_telegram_id(self, telegram_user_id: int) -> User | None:
        stmt = select(UserModel).where(UserModel.telegram_user_id == telegram_user_id)
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _to_entity(model) if model else None

    async def get_by_whatsapp_number(self, phone_number: str) -> User | None:
        stmt = select(UserModel).where(UserModel.whatsapp_phone_number == phone_number)
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _to_entity(model) if model else None

    async def add(self, user: User) -> User:
        model = UserModel(
            id=user.id,
            telegram_user_id=user.telegram_user_id,
            whatsapp_phone_number=user.whatsapp_phone_number,
            email=user.email,
            display_name=user.display_name,
            base_currency=user.base_currency,
            locale=user.locale,
            timezone=user.timezone,
            plan_id=user.plan_id,
            organization_id=user.organization_id,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_entity(model)

    async def update(self, user: User) -> User:
        model = await self._session.get(UserModel, user.id)
        if model is None:
            raise ValueError(f"user {user.id} not found")
        model.display_name = user.display_name
        model.email = user.email
        model.base_currency = user.base_currency
        model.locale = user.locale
        model.timezone = user.timezone
        model.plan_id = user.plan_id
        model.organization_id = user.organization_id
        model.deleted_at = user.deleted_at
        await self._session.flush()
        return _to_entity(model)
