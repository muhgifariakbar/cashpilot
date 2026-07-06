from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class RawOCRResult:
    """Provider-native shape, before ReceiptStructuringService normalizes it
    (OCR_PIPELINE.md §4). `fields` carries provider-specific data + per-field
    confidence; may be empty if the provider call failed outright."""

    provider: str
    fields: dict[str, Any]
    overall_confidence: float | None = None


class OCRProvider(ABC):
    """TDD §3. `azure_document_intelligence.py` is primary; `vision_fallback.py`
    (an AIProvider under the hood) implements this same interface so callers
    never branch on which one ran."""

    @abstractmethod
    async def extract(self, document_bytes: bytes, content_type: str) -> RawOCRResult: ...
