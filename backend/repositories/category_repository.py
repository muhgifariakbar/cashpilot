from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities.category import Category
from backend.domain.interfaces.repositories import CategoryRepository
from backend.models.category import Category as CategoryModel
from backend.models.category import CategoryMapping as CategoryMappingModel
from backend.models.transaction import Transaction as TransactionModel


def _to_entity(model: CategoryModel) -> Category:
    return Category(
        id=model.id,
        name=model.name,
        user_id=model.user_id,
        parent_category_id=model.parent_category_id,
        is_system_default=model.is_system_default,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SQLAlchemyCategoryRepository(CategoryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, category_id: UUID) -> Category | None:
        model = await self._session.get(CategoryModel, category_id)
        return _to_entity(model) if model else None

    async def get_by_name(self, user_id: UUID, name: str) -> Category | None:
        stmt = select(CategoryModel).where(
            CategoryModel.name == name,
            CategoryModel.deleted_at.is_(None),
            (CategoryModel.user_id == user_id) | (CategoryModel.user_id.is_(None)),
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _to_entity(model) if model else None

    async def add(self, category: Category) -> Category:
        model = CategoryModel(
            id=category.id,
            name=category.name,
            user_id=category.user_id,
            parent_category_id=category.parent_category_id,
            is_system_default=category.is_system_default,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_entity(model)

    async def update(self, category: Category) -> Category:
        model = await self._session.get(CategoryModel, category.id)
        if model is None:
            raise ValueError(f"category {category.id} not found")
        model.name = category.name
        model.parent_category_id = category.parent_category_id
        model.deleted_at = category.deleted_at
        await self._session.flush()
        return _to_entity(model)

    async def merge(self, old_category_id: UUID, new_category_id: UUID, user_id: UUID) -> None:
        """DATABASE.md Decision B: bulk-reassign transactions, soft-delete the
        merged-away category, write one redirect row — never a live join table."""
        await self._session.execute(
            update(TransactionModel)
            .where(
                TransactionModel.user_id == user_id,
                TransactionModel.category_id == old_category_id,
            )
            .values(category_id=new_category_id)
        )
        old_model = await self._session.get(CategoryModel, old_category_id)
        if old_model is not None:
            old_model.deleted_at = datetime.utcnow()
        self._session.add(
            CategoryMappingModel(
                user_id=user_id,
                old_category_id=old_category_id,
                new_category_id=new_category_id,
                mapping_type="merge",
            )
        )
        await self._session.flush()
