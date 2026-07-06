from __future__ import annotations

import re
from difflib import SequenceMatcher
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities.merchant import Merchant, MerchantMapping, MerchantMappingSource
from backend.domain.interfaces.repositories import MerchantRepository
from backend.models.merchant import Merchant as MerchantModel
from backend.models.merchant import MerchantMapping as MerchantMappingModel

_STORE_NUMBER_RE = re.compile(r"#\s?\d+|\bstore\s*\d+\b", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_FUZZY_MATCH_THRESHOLD = 0.88


def normalize_merchant_name(raw_name: str) -> str:
    """EXPENSE_PROCESSING.md §3 step 0: uppercase, collapse whitespace, strip
    trailing store-number/branch-code suffixes."""
    stripped = _STORE_NUMBER_RE.sub("", raw_name)
    collapsed = _WHITESPACE_RE.sub(" ", stripped).strip()
    return collapsed.upper()


def _to_entity(model: MerchantModel) -> Merchant:
    return Merchant(
        id=model.id,
        normalized_name=model.normalized_name,
        aliases=list(model.aliases),
        created_at=model.created_at,
    )


def _mapping_to_entity(model: MerchantMappingModel) -> MerchantMapping:
    return MerchantMapping(
        id=model.id,
        user_id=model.user_id,
        merchant_id=model.merchant_id,
        category_id=model.category_id,
        source=MerchantMappingSource(model.source),
        subcategory=model.subcategory,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SQLAlchemyMerchantRepository(MerchantRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def resolve_or_create(self, raw_name: str) -> Merchant:
        normalized = normalize_merchant_name(raw_name)

        exact = await self._session.execute(
            select(MerchantModel).where(MerchantModel.normalized_name == normalized)
        )
        model = exact.scalars().first()
        if model is not None:
            return _to_entity(model)

        # Fuzzy match against existing merchants' known aliases — a cheap,
        # deterministic similarity check, not an AI call (EXPENSE_PROCESSING §3).
        candidates = (await self._session.execute(select(MerchantModel))).scalars().all()
        for candidate in candidates:
            names_to_check = [candidate.normalized_name, *candidate.aliases]
            if any(
                SequenceMatcher(None, normalized, other).ratio() >= _FUZZY_MATCH_THRESHOLD
                for other in names_to_check
            ):
                if raw_name not in candidate.aliases:
                    candidate.aliases = [*candidate.aliases, raw_name]
                await self._session.flush()
                return _to_entity(candidate)

        # No match at all — race-safe upsert on the normalized_name unique
        # constraint, so two concurrent first-sightings from different users
        # append an alias instead of erroring or duplicating.
        stmt = (
            pg_insert(MerchantModel)
            .values(normalized_name=normalized, aliases=[raw_name])
            .on_conflict_do_update(
                index_elements=[MerchantModel.normalized_name],
                set_={"aliases": MerchantModel.aliases + [raw_name]},
            )
            .returning(MerchantModel)
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        row = result.first()
        assert row is not None
        return _to_entity(row[0])

    async def get_mapping(self, user_id: UUID, merchant_id: UUID) -> MerchantMapping | None:
        stmt = select(MerchantMappingModel).where(
            MerchantMappingModel.user_id == user_id,
            MerchantMappingModel.merchant_id == merchant_id,
        )
        result = await self._session.execute(stmt)
        model = result.scalars().first()
        return _mapping_to_entity(model) if model else None

    async def upsert_mapping(self, mapping: MerchantMapping) -> MerchantMapping:
        existing = await self._session.execute(
            select(MerchantMappingModel).where(
                MerchantMappingModel.user_id == mapping.user_id,
                MerchantMappingModel.merchant_id == mapping.merchant_id,
            )
        )
        model = existing.scalars().first()
        if model is None:
            model = MerchantMappingModel(
                id=mapping.id,
                user_id=mapping.user_id,
                merchant_id=mapping.merchant_id,
                category_id=mapping.category_id,
                subcategory=mapping.subcategory,
                source=mapping.source.value,
            )
            self._session.add(model)
        else:
            model.category_id = mapping.category_id
            model.subcategory = mapping.subcategory
            model.source = mapping.source.value
        await self._session.flush()
        return _mapping_to_entity(model)
