"""An invocation's input: bounded, and held to the input schema a workflow declares (``inputs`` in its definition)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...content_detection.scanner import Segment
from ...content_security.handling import ACTION_DENY, ACTION_REFUSE, SURFACE_GATEWAY
from ...content_security.handling_store import content_handling

MAX_INPUT_BYTES = 64 * 1024
_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,), "number": (int, float), "integer": (int,), "boolean": (bool,), "object": (dict,),
    "array": (list,),
}


class InputError(ValueError):
    def __init__(self, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.code, self.field = code, field

    def detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), **({"field": self.field} if self.field else {})}


def bounded_input(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InputError("input_not_an_object", "The input must be a JSON object.")
    if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_INPUT_BYTES:
        raise InputError("input_too_large", f"The input is larger than {MAX_INPUT_BYTES} bytes.")
    return value


def _matches(value: Any, kind: str) -> bool:
    if kind not in _TYPES:
        return False
    # bool is an int in Python; a declared number never takes true or false.
    return isinstance(value, _TYPES[kind]) and not (kind in ("number", "integer") and isinstance(value, bool))


def checked_against(schema: Any, value: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(schema, dict) or not schema:
        return value
    unknown = sorted(set(value) - set(schema))
    if unknown:
        raise InputError("input_unknown_field", f"The workflow takes no input {unknown[0]}.", unknown[0])
    for name, spec in schema.items():
        spec = spec if isinstance(spec, dict) else {}
        if name not in value:
            if spec.get("required"):
                raise InputError("input_missing", f"The input {name} is required.", name)
            continue
        if not _matches(value[name], str(spec.get("type") or "string")):
            raise InputError("input_wrong_type", f"The input {name} must be a {spec.get('type') or 'string'}.", name)
    return value


async def content_refusal(db: AsyncSession, workspace_id: str, value: dict[str, Any]) -> dict[str, Any] | None:
    from ...content_routing.decision import scan_for

    # Refused before anything starts, by the handling the Workspace's coding agents get at the gateway.
    if not value:
        return None
    plan = await content_handling(db, workspace_id, SURFACE_GATEWAY)
    examination = scan_for([Segment(json.dumps(value, ensure_ascii=False, sort_keys=True), "invocation_input")],
                           workspace_id).live
    if not examination.finished:  # never started on an input nobody could check
        return {"code": "content_scan_unfinished",
                "message": "The input could not be checked against the Workspace's content handling."}
    refused = sorted(examination.detected & plan.kinds(ACTION_REFUSE, ACTION_DENY))
    if not refused:
        return None
    return {"code": "content_refused", "kinds": refused,
            "message": "The Workspace's content handling refuses this input: " + ", ".join(refused)}


__all__ = ["MAX_INPUT_BYTES", "InputError", "bounded_input", "checked_against", "content_refusal"]
