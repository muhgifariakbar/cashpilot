from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from backend.domain.entities.receipt import StructuredReceipt

SchemaT = TypeVar("SchemaT")


class AIProvider(ABC):
    """TDD §2 / AI_ENGINE.md §1. Every method uses the provider's native
    structured-output/tool-calling mode — a schema-validation failure is a
    low-confidence signal, not a crash (AI_ENGINE.md §1)."""

    @abstractmethod
    async def extract(self, text: str, schema: type[SchemaT]) -> SchemaT: ...

    @abstractmethod
    async def classify_intent(self, text: str) -> str: ...

    @abstractmethod
    async def validate_ocr(self, raw_ocr: dict[str, Any], image: bytes) -> StructuredReceipt: ...

    @abstractmethod
    async def answer_analytics(self, question: str, aggregate_data: dict[str, Any]) -> str: ...
