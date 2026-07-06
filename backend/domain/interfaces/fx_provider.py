from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal


class FXProvider(ABC):
    """TDD §4. `get_rate` must resolve a historical rate for `on`, not just
    today's — a receipt from last Tuesday uses last Tuesday's rate."""

    @abstractmethod
    async def get_rate(self, base_currency: str, quote_currency: str, on: date) -> Decimal: ...
