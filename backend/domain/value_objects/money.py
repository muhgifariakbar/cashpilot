from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# Currencies conventionally displayed with no decimal places.
_ZERO_DECIMAL_CURRENCIES = {"IDR", "JPY", "KRW", "VND"}

_SYMBOLS = {
    "USD": "$",
    "IDR": "Rp",
    "SGD": "S$",
    "JPY": "¥",
    "EUR": "€",
    "GBP": "£",
}


@dataclass(frozen=True)
class Money:
    """Amount+currency arithmetic, no float drift (FOLDER_STRUCTURE.md)."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if len(self.currency) != 3:
            raise ValueError(f"currency must be an ISO-4217 code, got {self.currency!r}")

    def convert(self, rate: Decimal, to_currency: str) -> "Money":
        converted = (self.amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return Money(amount=converted, currency=to_currency)

    def format(self) -> str:
        symbol = _SYMBOLS.get(self.currency, f"{self.currency} ")
        if self.currency in _ZERO_DECIMAL_CURRENCIES:
            return f"{symbol}{self.amount:,.0f}"
        return f"{symbol}{self.amount:,.2f}"
