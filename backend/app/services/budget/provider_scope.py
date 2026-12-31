"""Which configured providers a call may reach, so that a provider's cap applies to every one of them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import BudgetPolicy, LLMProvider


@dataclass(frozen=True)
class CallProviders:
    provider_ids: frozenset[str]
    _runtimes: tuple[tuple[dict[str, Any], frozenset[str]], ...]

    def runtimes_of(self, policy: BudgetPolicy) -> list[dict[str, Any]]:
        # The runtimes a policy pays for; all of them when its provider was named by the caller only.
        everything = [runtime for runtime, _ids in self._runtimes]
        if not policy.provider_id:
            return everything
        return [runtime for runtime, ids in self._runtimes if policy.provider_id in ids] or everything


def _text(runtime: dict[str, Any], key: str) -> str:
    return str(runtime.get(key) or "").strip()


async def resolve_call_providers(
    db: AsyncSession, runtimes: list[dict[str, Any]] | None, *, project_id: str | None, provider_id: str | None = None
) -> CallProviders:
    runtimes = list(runtimes or [])
    ids = {_text(runtime, "provider_id") for runtime in runtimes} - {""}
    names = {_text(runtime, "provider_name") for runtime in runtimes} - {""}
    rows = (await db.execute(
        select(LLMProvider.id, LLMProvider.name, LLMProvider.project_id, LLMProvider.is_global)
        .where(or_(LLMProvider.id.in_(ids), LLMProvider.name.in_(names)))
    )).all() if ids or names else []
    known = {row.id for row in rows}
    by_name: dict[str, set[str]] = {}
    for row in rows:
        # Names are not unique across Workspaces; a name never selects another Workspace's own provider.
        if row.is_global or row.project_id is None or row.project_id == project_id:
            by_name.setdefault(row.name, set()).add(row.id)

    def providers_of(runtime: dict[str, Any]) -> frozenset[str]:
        explicit = _text(runtime, "provider_id")
        if explicit in known:
            return frozenset({explicit})
        return frozenset(by_name.get(_text(runtime, "provider_name"), ()))

    matched = tuple((runtime, providers_of(runtime)) for runtime in runtimes)
    named = {provider_id} if provider_id else set()
    return CallProviders(frozenset(named.union(*(found for _runtime, found in matched))), matched)


__all__ = ["CallProviders", "resolve_call_providers"]
