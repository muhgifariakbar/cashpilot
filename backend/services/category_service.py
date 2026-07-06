from __future__ import annotations

from uuid import UUID, uuid4

from backend.domain.entities.category import Category
from backend.domain.exceptions import (
    CategoryNotFoundError,
    CategoryOperationNotAllowedError,
    DuplicateCategoryNameError,
)
from backend.domain.interfaces.repositories import CategoryRepository


class CategoryService:
    """DATABASE.md Decision B: rename is a plain in-place name update
    (transactions reference category_id, never the name, so nothing to
    migrate); merge is bulk-reassignment + soft-delete + one redirect row,
    delegated to the repository. This layer's job is the validation the
    repository doesn't do: a category owned by another user, or a shared
    system-default category (`user_id is None`), must never be silently
    renamed or merged away out from under every other user."""

    def __init__(self, category_repository: CategoryRepository) -> None:
        self._repository = category_repository

    async def create(
        self, user_id: UUID, name: str, parent_category_id: UUID | None = None
    ) -> Category:
        if await self._repository.get_by_name(user_id, name) is not None:
            raise DuplicateCategoryNameError(f"category {name!r} already exists")
        category = Category(id=uuid4(), name=name, user_id=user_id, parent_category_id=parent_category_id)
        return await self._repository.add(category)

    async def rename(self, user_id: UUID, category_id: UUID, new_name: str) -> Category:
        category = await self._get_owned(user_id, category_id)

        existing = await self._repository.get_by_name(user_id, new_name)
        if existing is not None and existing.id != category_id:
            raise DuplicateCategoryNameError(f"category {new_name!r} already exists")

        category.name = new_name
        return await self._repository.update(category)

    async def merge(self, user_id: UUID, old_category_id: UUID, new_category_id: UUID) -> None:
        if old_category_id == new_category_id:
            raise CategoryOperationNotAllowedError("cannot merge a category into itself")

        old_category = await self._get_owned(user_id, old_category_id)
        new_category = await self._repository.get(new_category_id)
        if new_category is None or new_category.is_deleted():
            raise CategoryNotFoundError(f"category {new_category_id} not found")
        if new_category.user_id is not None and new_category.user_id != user_id:
            raise CategoryNotFoundError(f"category {new_category_id} not found")

        await self._repository.merge(old_category_id, new_category_id, user_id)

    async def _get_owned(self, user_id: UUID, category_id: UUID) -> Category:
        """A category eligible to be renamed or merged away: exists, not
        already soft-deleted, not a system default, and belongs to this user."""
        category = await self._repository.get(category_id)
        if category is None or category.is_deleted():
            raise CategoryNotFoundError(f"category {category_id} not found")
        if category.is_system_default:
            raise CategoryOperationNotAllowedError(
                "system-default categories cannot be renamed or merged away"
            )
        if category.user_id != user_id:
            raise CategoryNotFoundError(f"category {category_id} not found")
        return category
