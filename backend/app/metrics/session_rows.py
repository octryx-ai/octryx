"""Rows a session already holds, found through the mapper registry of the written row (never a database load)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import registry


@lru_cache(maxsize=32)
def _model(models: registry, table: str) -> type[Any]:
    # A missing table raises, so a miss is never cached: its model may be mapped later.
    return next(mapper.class_ for mapper in models.mappers
                if mapper.inherits is None and getattr(mapper.local_table, "name", None) == table)


def held_row(session: Any, row: Any, table: str, key: Any) -> Any:
    try:
        model = _model(inspect(row).mapper.registry, table)
    except StopIteration:  # not mapped, so the session cannot hold one
        return None
    return session.identity_map.get(session.identity_key(model, key))


__all__ = ["held_row"]
