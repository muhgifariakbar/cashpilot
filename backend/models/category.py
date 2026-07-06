from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, TimestampMixin, UUIDPKMixin

CategoryMappingType = Enum("merge", name="category_mapping_type_enum")


class Category(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "categories"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String, nullable=False)
    parent_category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))
    is_system_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None]


class CategoryMapping(Base, UUIDPKMixin):
    """DATABASE.md Decision B — an audit/redirect log for merges, not a live
    join table. Renames just update Category.name directly."""

    __tablename__ = "category_mappings"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    old_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"), nullable=False)
    new_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"), nullable=False)
    mapping_type: Mapped[str] = mapped_column(CategoryMappingType, nullable=False, default="merge")
    created_at: Mapped[datetime]
