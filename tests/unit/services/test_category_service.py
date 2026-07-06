from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from backend.domain.entities.category import Category
from backend.domain.exceptions import (
    CategoryNotFoundError,
    CategoryOperationNotAllowedError,
    DuplicateCategoryNameError,
)
from backend.services.category_service import CategoryService


class FakeCategoryRepository:
    def __init__(self, categories: list[Category]) -> None:
        self._categories = {c.id: c for c in categories}
        self.merge_calls: list[tuple] = []

    async def get(self, category_id):
        return self._categories.get(category_id)

    async def get_by_name(self, user_id, name):
        for c in self._categories.values():
            if c.name == name and c.deleted_at is None and (c.user_id == user_id or c.user_id is None):
                return c
        return None

    async def add(self, category: Category) -> Category:
        self._categories[category.id] = category
        return category

    async def update(self, category: Category) -> Category:
        self._categories[category.id] = category
        return category

    async def merge(self, old_category_id, new_category_id, user_id) -> None:
        self.merge_calls.append((old_category_id, new_category_id, user_id))
        self._categories[old_category_id].deleted_at = datetime.utcnow()


def _make_category(**overrides) -> Category:
    defaults = dict(id=uuid4(), name="Coffee", user_id=uuid4())
    defaults.update(overrides)
    return Category(**defaults)


# --- create --------------------------------------------------------------

async def test_create_adds_a_new_user_owned_category():
    user_id = uuid4()
    repo = FakeCategoryRepository(categories=[])
    service = CategoryService(repo)

    category = await service.create(user_id, "Subscriptions")

    assert category.user_id == user_id
    assert category.name == "Subscriptions"
    assert await repo.get(category.id) == category


async def test_create_rejects_a_duplicate_name_for_the_same_user():
    user_id = uuid4()
    repo = FakeCategoryRepository(categories=[_make_category(name="Food", user_id=user_id)])
    service = CategoryService(repo)

    with pytest.raises(DuplicateCategoryNameError):
        await service.create(user_id, "Food")


# --- rename ----------------------------------------------------------------

async def test_rename_updates_the_category_name():
    user_id = uuid4()
    category = _make_category(name="Coffee", user_id=user_id)
    repo = FakeCategoryRepository(categories=[category])
    service = CategoryService(repo)

    renamed = await service.rename(user_id, category.id, "Beverages")

    assert renamed.name == "Beverages"
    assert (await repo.get(category.id)).name == "Beverages"


async def test_rename_rejects_a_name_already_used_by_another_category():
    user_id = uuid4()
    coffee = _make_category(name="Coffee", user_id=user_id)
    food = _make_category(name="Food", user_id=user_id)
    repo = FakeCategoryRepository(categories=[coffee, food])
    service = CategoryService(repo)

    with pytest.raises(DuplicateCategoryNameError):
        await service.rename(user_id, coffee.id, "Food")


async def test_rename_raises_not_found_for_a_missing_category():
    service = CategoryService(FakeCategoryRepository(categories=[]))

    with pytest.raises(CategoryNotFoundError):
        await service.rename(uuid4(), uuid4(), "Anything")


async def test_rename_protects_a_system_default_category():
    system_category = _make_category(name="Groceries", user_id=None, is_system_default=True)
    repo = FakeCategoryRepository(categories=[system_category])
    service = CategoryService(repo)

    with pytest.raises(CategoryOperationNotAllowedError):
        await service.rename(uuid4(), system_category.id, "Renamed")


async def test_rename_rejects_another_users_category():
    owner_id = uuid4()
    category = _make_category(user_id=owner_id)
    repo = FakeCategoryRepository(categories=[category])
    service = CategoryService(repo)

    with pytest.raises(CategoryNotFoundError):
        await service.rename(uuid4(), category.id, "Hijacked")


# --- merge -------------------------------------------------------------------

async def test_merge_delegates_to_the_repository():
    user_id = uuid4()
    old = _make_category(name="Coffee", user_id=user_id)
    new = _make_category(name="Food", user_id=user_id)
    repo = FakeCategoryRepository(categories=[old, new])
    service = CategoryService(repo)

    await service.merge(user_id, old.id, new.id)

    assert repo.merge_calls == [(old.id, new.id, user_id)]


async def test_merge_allows_merging_into_a_system_default_category():
    user_id = uuid4()
    old = _make_category(name="Coffee", user_id=user_id)
    system_food = _make_category(name="Food", user_id=None, is_system_default=True)
    repo = FakeCategoryRepository(categories=[old, system_food])
    service = CategoryService(repo)

    await service.merge(user_id, old.id, system_food.id)

    assert repo.merge_calls == [(old.id, system_food.id, user_id)]


async def test_merge_rejects_merging_a_category_into_itself():
    user_id = uuid4()
    category = _make_category(user_id=user_id)
    repo = FakeCategoryRepository(categories=[category])
    service = CategoryService(repo)

    with pytest.raises(CategoryOperationNotAllowedError):
        await service.merge(user_id, category.id, category.id)


async def test_merge_rejects_merging_away_a_system_default_category():
    user_id = uuid4()
    system_category = _make_category(name="Groceries", user_id=None, is_system_default=True)
    target = _make_category(name="Food", user_id=user_id)
    repo = FakeCategoryRepository(categories=[system_category, target])
    service = CategoryService(repo)

    with pytest.raises(CategoryOperationNotAllowedError):
        await service.merge(user_id, system_category.id, target.id)

    assert repo.merge_calls == []


async def test_merge_rejects_a_target_category_owned_by_another_user():
    user_id = uuid4()
    old = _make_category(user_id=user_id)
    someone_elses = _make_category(user_id=uuid4())
    repo = FakeCategoryRepository(categories=[old, someone_elses])
    service = CategoryService(repo)

    with pytest.raises(CategoryNotFoundError):
        await service.merge(user_id, old.id, someone_elses.id)

    assert repo.merge_calls == []
