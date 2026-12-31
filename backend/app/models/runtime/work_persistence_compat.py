"""Stored Work columns, JSON keys and values retained for old records and confirmed previews."""

from __future__ import annotations

from typing import Any

from app.compatibility.storage import (
    LINKED_ITEMS_COLUMN,
    PAGE_REFERENCES_KEY,
    PREVIEW_COLUMN,
    PREVIEW_KEY,
    PROJECT_KEYS_COLUMN,
    UNNAMED_PAGE_PROVIDER,
    UNNAMED_REPOSITORY_PROVIDER,
    UPDATED_AT_KEY,
    WRITES_KEY,
    StoredLinkedItemNames,
    StoredPreviewNames,
    StoredProjectKeyNames,
    StoredReviewerAccounts,
)


def stored_preview(mode: str, *, writes: bool = False, **details: Any) -> dict[str, Any]:
    return {"mode": mode, WRITES_KEY: writes, **details}


__all__ = [
    "LINKED_ITEMS_COLUMN",
    "PAGE_REFERENCES_KEY",
    "PREVIEW_COLUMN",
    "PREVIEW_KEY",
    "PROJECT_KEYS_COLUMN",
    "StoredLinkedItemNames",
    "StoredPreviewNames",
    "StoredProjectKeyNames",
    "StoredReviewerAccounts",
    "UNNAMED_PAGE_PROVIDER",
    "UNNAMED_REPOSITORY_PROVIDER",
    "UPDATED_AT_KEY",
    "WRITES_KEY",
    "stored_preview",
]
