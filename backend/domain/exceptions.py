from __future__ import annotations


class DomainError(Exception):
    """Base class for all domain-level errors."""


class TransactionNotFoundError(DomainError):
    pass


class AmbiguousTransactionError(DomainError):
    """ARCHITECTURE.md Flow C: more than one candidate matched an edit/undo
    reference (e.g. "yesterday's coffee") — caller must disambiguate with the
    user rather than guessing."""

    def __init__(self, candidates: list):
        self.candidates = candidates
        super().__init__(f"{len(candidates)} ambiguous candidates")


class UsageLimitExceededError(DomainError):
    """SUBSCRIPTION_ARCHITECTURE.md §2 — raised at the pending_confirmation ->
    active transition, never at initial extraction-write."""


class InvalidCurrencyError(DomainError):
    pass


class SplitBillSelectionEmptyError(DomainError):
    pass


class CategoryNotFoundError(DomainError):
    pass


class DuplicateCategoryNameError(DomainError):
    pass


class CategoryOperationNotAllowedError(DomainError):
    """Raised for a mutation that would corrupt shared state: renaming/merging
    away a system-default category (user_id is None, shared by every user), or
    merging a category into itself."""
