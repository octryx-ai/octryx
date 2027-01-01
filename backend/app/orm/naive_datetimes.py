"""Columns without a time zone hold UTC: an aware datetime is converted before the flush writes it."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, event
from sqlalchemy.orm import Session


def _coerce_aware_datetime_to_naive_utc(value: object) -> object:
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _normalize_naive_datetime_columns(instance: object) -> None:
    mapper = getattr(instance, "__mapper__", None)
    if mapper is None:
        return
    for column_attr in mapper.column_attrs:
        columns = getattr(column_attr, "columns", ())
        if len(columns) != 1:
            continue
        column = columns[0]
        if not isinstance(column.type, DateTime) or column.type.timezone:
            continue
        current_value = getattr(instance, column_attr.key, None)
        normalized_value = _coerce_aware_datetime_to_naive_utc(current_value)
        if normalized_value is not current_value:
            setattr(instance, column_attr.key, normalized_value)


def _normalize_session_datetimes(session: Session, _flush_context, _instances) -> None:
    for instance in set(session.new).union(session.dirty):
        _normalize_naive_datetime_columns(instance)


def install() -> None:
    if not event.contains(Session, "before_flush", _normalize_session_datetimes):
        event.listen(Session, "before_flush", _normalize_session_datetimes)


__all__ = ["install"]
