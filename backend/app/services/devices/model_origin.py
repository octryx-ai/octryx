"""Whether a target's model was asked for or filled in by the platform; a name alone cannot tell once both are equal."""

from __future__ import annotations

from typing import Any

ORIGIN_KEY = "model_origin"
EXPLICIT, DEFAULT, PHASE = "explicit", "default", "phase"
_ORIGINS = (EXPLICIT, DEFAULT, PHASE)
_KEPT_KEY = "kept"
_HISTORICAL_DEFAULT_KEY = "model_default"

Target = dict[str, Any]


def _model(target: Target | None) -> str:
    return str((target or {}).get("model") or "").strip()


def model_origin(target: Target | None) -> str:
    # "" for a target stored before origins were: ambiguous, its reader decides as it did then.
    model, stored = _model(target), target or {}
    if not model:
        return ""
    if ORIGIN_KEY not in stored:
        return DEFAULT if stored.get(_HISTORICAL_DEFAULT_KEY) else ""
    recorded = stored[ORIGIN_KEY]
    if not isinstance(recorded, dict) or recorded.get("model") != model or recorded.get("origin") not in _ORIGINS:
        return ""
    return str(recorded["origin"])


def model_fields(model: str, *, origin: str = "", requested: str = "", kept: Target | None = None) -> Target:
    # The origin names its model, so a copy of the target with another model never inherits it. A phase's model also
    # keeps the one it stands in for (``own_model``).
    fields: Target = {"model": model}
    if requested and requested != model:
        fields["model_requested"] = requested
    if model and origin in _ORIGINS:
        fields[ORIGIN_KEY] = {"model": model, "origin": origin,
                              **({_KEPT_KEY: kept} if kept and origin == PHASE else {})}
    return fields


def own_model(target: Target | None) -> Target:
    origin = model_origin(target)
    if target is None or origin != PHASE:
        return {"model": _model(target), "origin": origin} if _model(target) else {}
    kept = target[ORIGIN_KEY].get(_KEPT_KEY)
    return dict(kept) if isinstance(kept, dict) else {}


def without_phase_model(target: Target) -> Target:
    if model_origin(target) != PHASE:
        return target
    own = own_model(target)
    rest = {key: value for key, value in target.items() if key not in (ORIGIN_KEY, "model_requested")}
    return {**rest, **model_fields(_model(own), origin=str(own.get("origin") or ""))}


def _recorded_origin(model: str, recorded: Target | None) -> str | None:
    if model == _model(recorded):
        return model_origin(recorded)
    own = own_model(recorded)
    return str(own.get("origin") or "") if model == _model(own) else None


def requested_target(target: Target | None, raw: Any) -> Target | None:
    # A model named without an origin was asked for; a copied target says itself that it holds a default.
    model = _model(target)
    if target is None or not model:
        return target
    known = model_origin({**raw, "model": model}) if isinstance(raw, dict) else ""
    return {**target, **model_fields(model, origin=known if known == DEFAULT else EXPLICIT)}


def named_target(target: Target, recorded: Target | None, *, chosen: bool = False) -> Target:
    # A client fills its picker from the thread: repeating a recorded model is a choice only when it says so.
    model = _model(target)
    known = None if chosen else _recorded_origin(model, recorded)
    return {**target, **model_fields(model, origin=EXPLICIT if known is None else known)}


def turn_origin(target: Target, recorded: Target | None) -> str:
    model = _model(target)
    if not model:
        return DEFAULT
    return model_origin(target) or _recorded_origin(model, recorded) or ""


__all__ = ["DEFAULT", "EXPLICIT", "PHASE", "model_fields", "model_origin", "named_target", "own_model",
           "requested_target", "turn_origin", "without_phase_model"]
