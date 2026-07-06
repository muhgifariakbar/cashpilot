from __future__ import annotations

from datetime import date
from uuid import UUID

from backend.domain.entities.user import User
from backend.domain.exceptions import InvalidCurrencyError
from backend.domain.interfaces.fx_provider import FXProvider
from backend.domain.interfaces.repositories import UserRepository
from backend.domain.value_objects.money import Money


class CurrencyService:
    """TDD §4 conversion + TDD §8 base-currency change. Depends only on the
    FXProvider/UserRepository interfaces, never a concrete provider (FOLDER_
    STRUCTURE.md dependency rule) — the caller wires in whichever FXProvider
    is configured."""

    def __init__(self, fx_provider: FXProvider, user_repository: UserRepository) -> None:
        self._fx_provider = fx_provider
        self._user_repository = user_repository

    async def convert(self, amount: Money, to_currency: str, on: date) -> Money:
        to_currency = to_currency.upper()
        if len(to_currency) != 3:
            raise InvalidCurrencyError(f"{to_currency!r} is not a valid ISO-4217 code")
        if amount.currency == to_currency:
            return amount
        rate = await self._fx_provider.get_rate(amount.currency, to_currency, on)
        return amount.convert(rate, to_currency)

    async def change_base_currency(self, user_id: UUID, new_currency: str) -> User:
        """TDD §8: changes only the default used for new transactions — never
        rewrites amount_base/fx_rate on existing rows."""
        new_currency = new_currency.upper()
        if len(new_currency) != 3:
            raise InvalidCurrencyError(f"{new_currency!r} is not a valid ISO-4217 code")
        user = await self._user_repository.get(user_id)
        if user is None:
            raise ValueError(f"user {user_id} not found")
        user.base_currency = new_currency
        return await self._user_repository.update(user)
