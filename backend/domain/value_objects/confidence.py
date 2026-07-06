from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

# TDD §6: confirmation threshold. OCR_PIPELINE.md §3 uses a separate, lower
# threshold (0.6) to decide primary-vs-fallback OCR provider trust.
DEFAULT_CONFIRMATION_THRESHOLD = Decimal("0.75")
OCR_FALLBACK_THRESHOLD = Decimal("0.6")


@dataclass(frozen=True)
class FieldConfidence:
    name: str
    score: Decimal
    weight: Decimal = Decimal("1")


@dataclass(frozen=True)
class BlendedConfidence:
    """TDD §6: a blend of provider-native + heuristic signals, never a single
    signal alone. A missing critical field must be passed in as score=0, not
    omitted, per OCR_PIPELINE.md §2."""

    fields: tuple[FieldConfidence, ...]

    @property
    def score(self) -> Decimal:
        if not self.fields:
            return Decimal("0")
        total_weight = sum((f.weight for f in self.fields), Decimal("0"))
        if total_weight == 0:
            return Decimal("0")
        weighted_sum = sum((f.score * f.weight for f in self.fields), Decimal("0"))
        return weighted_sum / total_weight

    def needs_confirmation(self, threshold: Decimal = DEFAULT_CONFIRMATION_THRESHOLD) -> bool:
        return self.score < threshold
