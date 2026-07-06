from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from backend.domain.entities.user import User
from backend.domain.exceptions import InvalidCurrencyError
from backend.domain.value_objects.money import Money
from backend.services.currency_service import CurrencyService


class FakeFXProvider:
    """Records every call so tests can assert the rate/date actually used —
    the point being verified is that historical rates are requested, never
    today's rate substituted silently (TDD §4)."""

    def __init__(self, rate: Decimal) -> None:
        self.rate = rate
        self.calls: list[tuple[str, str, date]] = []

    async def get_rate(self, base_currency: str, quote_currency: str, on: date) -> Decimal:
        self.calls.append((base_currency, quote_currency, on))
        return self.rate


class FakeUserRepository:
    def __init__(self, user: User) -> None:
        self._users = {user.id: user}

    async def get(self, user_id):
        return self._users.get(user_id)

    async def get_by_telegram_id(self, telegram_user_id):
        raise NotImplementedError

    async def get_by_whatsapp_number(self, phone_number):
        raise NotImplementedError

    async def add(self, user: User) -> User:
        self._users[user.id] = user
        return user

    async def update(self, user: User) -> User:
        self._users[user.id] = user
        return user


async def test_convert_uses_historical_rate_for_the_given_date():
    fx = FakeFXProvider(rate=Decimal("0.000065"))
    service = CurrencyService(fx_provider=fx, user_repository=FakeUserRepository(user=_make_user()))
    on = date(2026, 6, 30)

    result = await service.convert(Money(Decimal("100000"), "IDR"), "USD", on=on)

    assert result == Money(Decimal("6.50"), "USD")
    assert fx.calls == [("IDR", "USD", on)]


async def test_convert_is_a_no_op_when_currencies_already_match():
    fx = FakeFXProvider(rate=Decimal("1.23"))
    service = CurrencyService(fx_provider=fx, user_repository=FakeUserRepository(user=_make_user()))

    result = await service.convert(Money(Decimal("50"), "USD"), "usd", on=date(2026, 6, 30))

    assert result == Money(Decimal("50"), "USD")
    assert fx.calls == []  # never calls the provider for a same-currency "conversion"


async def test_convert_rejects_a_malformed_currency_code():
    service = CurrencyService(fx_provider=FakeFXProvider(rate=Decimal("1")), user_repository=FakeUserRepository(user=_make_user()))

    with pytest.raises(InvalidCurrencyError):
        await service.convert(Money(Decimal("50"), "USD"), "dollars", on=date(2026, 6, 30))


async def test_change_base_currency_updates_the_user_without_touching_transactions():
    user = _make_user(base_currency="IDR")
    repo = FakeUserRepository(user=user)
    service = CurrencyService(fx_provider=FakeFXProvider(rate=Decimal("1")), user_repository=repo)

    updated = await service.change_base_currency(user.id, "sgd")

    assert updated.base_currency == "SGD"
    assert (await repo.get(user.id)).base_currency == "SGD"


async def test_change_base_currency_rejects_unknown_user():
    service = CurrencyService(
        fx_provider=FakeFXProvider(rate=Decimal("1")),
        user_repository=FakeUserRepository(user=_make_user()),
    )

    with pytest.raises(ValueError):
        await service.change_base_currency(uuid4(), "USD")


def _make_user(base_currency: str = "IDR") -> User:
    return User(id=uuid4(), base_currency=base_currency)
