"""Persisted catalog pricing of one model row, and the per-token-class charge it implies."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ...models import LLMModel, LLMProvider

_ONE_MILLION = Decimal("1000000")
_ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class ModelPricing:
    input: Decimal | None = None
    output: Decimal | None = None
    cache_read: Decimal | None = None
    cache_write: Decimal | None = None

    @classmethod
    def from_rates(cls, input: Any, output: Any, cache_read: Any, cache_write: Any) -> ModelPricing:
        # A missing rate stays None: unpriced, not free.
        rates = (input, output, cache_read, cache_write)
        return cls(*(None if rate is None else Decimal(str(rate)) for rate in rates))

    @property
    def priced(self) -> bool:
        return self.input is not None or self.output is not None

    @property
    def has_cache_rates(self) -> bool:
        return self.cache_read is not None and self.cache_write is not None

    def charge(
        self,
        *,
        prompt_tokens: int,
        completion_tokens: int,
        cache_read_tokens: int = 0,
        cache_creation_tokens: int = 0,
    ) -> Decimal:
        total = Decimal(prompt_tokens) * (self.input or _ZERO) + Decimal(completion_tokens) * (self.output or _ZERO)
        if self.has_cache_rates:
            total += Decimal(max(0, cache_read_tokens)) * self.cache_read
            total += Decimal(max(0, cache_creation_tokens)) * self.cache_write
        return total / _ONE_MILLION


async def resolve_model_pricing(db: AsyncSession, *, provider_name: str, model_id: str) -> ModelPricing:
    provider_alias = aliased(LLMProvider)
    stmt = (
        select(
            LLMModel.pricing_input,
            LLMModel.pricing_output,
            LLMModel.pricing_cache_read,
            LLMModel.pricing_cache_write,
        )
        .join(provider_alias, LLMModel.provider_id == provider_alias.id)
        .where(provider_alias.name == provider_name, LLMModel.model_id == model_id)
        .order_by(provider_alias.is_global.desc(), LLMModel.is_active.desc())
        .limit(1)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        return ModelPricing()
    return ModelPricing.from_rates(*row)


__all__ = ["ModelPricing", "resolve_model_pricing"]
