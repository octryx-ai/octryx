"""The Product Run stamp on a turn's execution snapshot: its closed format, written and read here only."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from ..turn_execution_contract import TURN_EXECUTION_SNAPSHOT_KEY

PRODUCT_RUN_STAMP_KEY = "product_run"
PRODUCT_RUN_STAMP_VERSION = "product_run_stamp.v1"
STAMP_BOUND = "bound"
STAMP_UNSCOPED = "unscoped"
_STAMP_STATUSES = frozenset({STAMP_BOUND, STAMP_UNSCOPED})
_MAX_ATTEMPT_NUMBER = 1_000_000

StampReadStatus = Literal["bound", "unscoped", "missing", "malformed"]


def _is_canonical_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _is_attempt_number(value: Any) -> bool:
    return type(value) is int and 1 <= value <= _MAX_ATTEMPT_NUMBER


def bound_stamp(*, run_id: str, attempt_id: str, attempt_number: int, origin: str) -> dict[str, Any]:
    if not (_is_canonical_uuid(run_id) and _is_canonical_uuid(attempt_id)):
        raise ValueError("product run stamp requires canonical UUID ids")
    if not _is_attempt_number(attempt_number):
        raise ValueError("product run stamp requires a positive attempt number")
    return {
        "version": PRODUCT_RUN_STAMP_VERSION,
        "status": STAMP_BOUND,
        "run_id": run_id,
        "attempt_id": attempt_id,
        "attempt_number": attempt_number,
        "origin": origin,
    }


def unscoped_stamp(*, origin: str) -> dict[str, Any]:
    return {"version": PRODUCT_RUN_STAMP_VERSION, "status": STAMP_UNSCOPED, "origin": origin}


@dataclass(frozen=True, slots=True)
class ProductRunStampRead:
    status: StampReadStatus
    run_id: str | None = None
    attempt_id: str | None = None
    attempt_number: int | None = None
    origin: str | None = None


def read_product_run_stamp(context_snapshot: Any) -> ProductRunStampRead:
    context = context_snapshot if isinstance(context_snapshot, dict) else {}
    snapshot = context.get(TURN_EXECUTION_SNAPSHOT_KEY)
    if not isinstance(snapshot, dict) or PRODUCT_RUN_STAMP_KEY not in snapshot:
        return ProductRunStampRead("missing")
    raw = snapshot[PRODUCT_RUN_STAMP_KEY]
    if not isinstance(raw, dict) or raw.get("version") != PRODUCT_RUN_STAMP_VERSION:
        return ProductRunStampRead("malformed")
    status = raw.get("status")
    origin = raw.get("origin") if isinstance(raw.get("origin"), str) else None
    if status not in _STAMP_STATUSES or origin is None:
        return ProductRunStampRead("malformed")
    if status == STAMP_UNSCOPED:
        if any(key in raw for key in ("run_id", "attempt_id", "attempt_number")):
            return ProductRunStampRead("malformed")
        return ProductRunStampRead(STAMP_UNSCOPED, origin=origin)
    run_id, attempt_id, number = raw.get("run_id"), raw.get("attempt_id"), raw.get("attempt_number")
    if not (_is_canonical_uuid(run_id) and _is_canonical_uuid(attempt_id) and _is_attempt_number(number)):
        return ProductRunStampRead("malformed")
    return ProductRunStampRead(STAMP_BOUND, run_id, attempt_id, number, origin)


def is_stamped_for(context_snapshot: Any, *, run_id: str, attempt_id: str) -> bool:
    stamp = read_product_run_stamp(context_snapshot)
    return stamp.status == STAMP_BOUND and (stamp.run_id, stamp.attempt_id) == (run_id, attempt_id)


__all__ = [
    "PRODUCT_RUN_STAMP_KEY",
    "PRODUCT_RUN_STAMP_VERSION",
    "STAMP_BOUND",
    "STAMP_UNSCOPED",
    "ProductRunStampRead",
    "StampReadStatus",
    "bound_stamp",
    "is_stamped_for",
    "read_product_run_stamp",
    "unscoped_stamp",
]
