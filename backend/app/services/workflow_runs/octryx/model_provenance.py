"""Whether a run turn's model was chosen by a person or the workflow, or filled in by the platform."""

from __future__ import annotations

from typing import Any

from ....models import WorkflowRun
from ...devices.model_origin import DEFAULT, EXPLICIT, PHASE, model_fields, model_origin
from .seat_models import class_default_models

GOVERNED_DEFAULTS_KEY = "governed_default_models"


def note_governed_default(run: WorkflowRun, model: str) -> None:
    # A started turn writes its model onto the thread, where the next phase would read it as a person's choice.
    known = list(dict(run.context or {}).get(GOVERNED_DEFAULTS_KEY) or [])
    if model and model not in known:
        run.context = {**dict(run.context or {}), GOVERNED_DEFAULTS_KEY: [*known, model]}


def is_chosen_model(run: WorkflowRun, model: str, target: dict[str, Any] | None = None) -> bool:
    from ..runtime_target.target import stored_target

    if not model:
        return False
    stored = stored_target(run) or {}
    origins = {model_origin(item) for item in (stored, target or {}) if item.get("model") == model}
    if origins & {EXPLICIT, PHASE}:
        return True
    if stored.get("model") == model and stored.get("chosen_by") and model_origin(stored) != DEFAULT:
        return True  # a person's target; a profile switch copies the thread's model without one
    if DEFAULT in origins:
        return False
    defaults = dict(run.context or {}).get(GOVERNED_DEFAULTS_KEY) or []
    return model not in defaults and model not in class_default_models(run)


def inherited_target(run: WorkflowRun) -> dict[str, Any] | None:
    # A target stored before origins were is judged once here: its copy would lose what this run knows about it.
    from ..runtime_target.target import stored_target

    stored = stored_target(run)
    model = str((stored or {}).get("model") or "")
    if stored is None or not model or model_origin(stored):
        return stored
    return {**stored, **model_fields(model, origin=EXPLICIT if is_chosen_model(run, model) else DEFAULT)}


__all__ = ["GOVERNED_DEFAULTS_KEY", "inherited_target", "is_chosen_model", "note_governed_default"]
