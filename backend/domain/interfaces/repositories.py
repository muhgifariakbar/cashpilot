from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from uuid import UUID

from backend.domain.entities.category import Category
from backend.domain.entities.merchant import Merchant, MerchantMapping
from backend.domain.entities.transaction import Transaction
from backend.domain.entities.user import User


class TransactionRepository(ABC):
    @abstractmethod
    async def get(self, transaction_id: UUID) -> Transaction | None: ...

    @abstractmethod
    async def add(self, transaction: Transaction) -> Transaction: ...

    @abstractmethod
    async def update(self, transaction: Transaction) -> Transaction: ...

    @abstractmethod
    async def find_recent_by_category(
        self, user_id: UUID, category_id: UUID, start: date, end: date
    ) -> list[Transaction]: ...

    @abstractmethod
    async def find_possible_duplicate(
        self, user_id: UUID, amount_original: object, merchant_id: UUID | None, within_minutes: int
    ) -> Transaction | None: ...

    @abstractmethod
    async def most_recent_active(self, user_id: UUID) -> Transaction | None: ...


class CategoryRepository(ABC):
    @abstractmethod
    async def get(self, category_id: UUID) -> Category | None: ...

    @abstractmethod
    async def get_by_name(self, user_id: UUID, name: str) -> Category | None: ...

    @abstractmethod
    async def add(self, category: Category) -> Category: ...

    @abstractmethod
    async def update(self, category: Category) -> Category: ...

    @abstractmethod
    async def merge(self, old_category_id: UUID, new_category_id: UUID, user_id: UUID) -> None:
        """DATABASE.md Decision B: bulk-reassigns transactions, soft-deletes
        old_category_id, writes one category_mappings redirect row."""
        ...


class MerchantRepository(ABC):
    @abstractmethod
    async def resolve_or_create(self, raw_name: str) -> Merchant:
        """EXPENSE_PROCESSING.md §3 step 0: normalize, fuzzy-match aliases,
        upsert on the normalized_name unique constraint."""
        ...

    @abstractmethod
    async def get_mapping(self, user_id: UUID, merchant_id: UUID) -> MerchantMapping | None: ...

    @abstractmethod
    async def upsert_mapping(self, mapping: MerchantMapping) -> MerchantMapping: ...


class UserRepository(ABC):
    @abstractmethod
    async def get(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    async def get_by_telegram_id(self, telegram_user_id: int) -> User | None: ...

    @abstractmethod
    async def get_by_whatsapp_number(self, phone_number: str) -> User | None: ...

    @abstractmethod
    async def add(self, user: User) -> User: ...

    @abstractmethod
    async def update(self, user: User) -> User: ...
