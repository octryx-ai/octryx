"""The model listing a provider returns, checked and keyed by model id before any catalog row is read or written."""

from __future__ import annotations

from typing import Any

from app.agent.contracts.runtime_errors import ModelCatalogSyncError

MODEL_SYNC_STATE_VALIDATION_FAILED = "validation_failed"


def normalize_model_catalog_payload(raw_models: Any) -> tuple[list[dict[str, Any]], int]:
    # Return the usable entries and the number of ignored ones; a listing that is not a list is refused.

    if raw_models is None:
        raise ModelCatalogSyncError(
            MODEL_SYNC_STATE_VALIDATION_FAILED,
            "Provider model catalog returned an empty response instead of a list.",
            error_class="EmptyModelCatalogPayload",
        )
    if not isinstance(raw_models, list):
        raise ModelCatalogSyncError(
            MODEL_SYNC_STATE_VALIDATION_FAILED,
            "Provider model catalog returned a non-list response.",
            error_class=type(raw_models).__name__,
        )

    models: list[dict[str, Any]] = []
    ignored = 0
    for item in raw_models:
        if not isinstance(item, dict):
            ignored += 1
            continue
        model_id = str(item.get("id") or item.get("model_id") or "").strip()
        if not model_id:
            ignored += 1
            continue
        models.append({**item, "id": model_id, "model_id": model_id})
    return models, ignored


__all__ = ["MODEL_SYNC_STATE_VALIDATION_FAILED", "normalize_model_catalog_payload"]
