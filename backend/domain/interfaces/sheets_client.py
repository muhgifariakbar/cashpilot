from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Sequence


@dataclass
class SheetWrite:
    tab: str
    row_number: int
    values: Sequence[Any]


class SheetsClient(ABC):
    """TDD §7 / SHEETS_SYNCHRONIZATION.md. `read_id_column` backs the row-identity
    verification (TDD §7 "Sheet row identity") — read once per tick, not once
    per row (TDD §7's batching addendum)."""

    @abstractmethod
    async def create_spreadsheet(self, title: str, tabs: Sequence[str]) -> str: ...

    @abstractmethod
    async def write_header(self, spreadsheet_id: str, tab: str, header: Sequence[str]) -> None: ...

    @abstractmethod
    async def read_id_column(self, spreadsheet_id: str, tab: str) -> list[str]: ...

    @abstractmethod
    async def batch_update(self, spreadsheet_id: str, writes: Sequence[SheetWrite]) -> None: ...

    @abstractmethod
    async def append_row(self, spreadsheet_id: str, tab: str, values: Sequence[Any]) -> int:
        """Returns the new row_number."""
        ...
