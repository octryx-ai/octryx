"""Model families, matched by name. Imports nothing of the app: the models ask it while they write a row."""

from __future__ import annotations

from collections.abc import Callable

PREMIUM_REASONING_MODEL_FAMILIES: tuple[str, ...] = (
    "sonnet",
    "opus",
)
FAST_REASONING_MODEL_FAMILIES: tuple[str, ...] = (
    "haiku",
    "flash",
)
HAIKU_MODEL_FAMILIES: tuple[str, ...] = ("haiku",)
# The lite/micro Nova tiers answer coding turns with text instead of tool calls. This is the seed; the live list
# is admin data (``policy_lists.weak_model_families``).
WEAK_CODING_MODEL_FAMILIES: tuple[str, ...] = (
    "haiku",
    "flash",
    "gpt-3.5",
    "gemma",
    "nova-lite",
    "nova-2-lite",
    "nova-micro",
)


def normalize_model_family_name(model_id: str) -> str:
    return str(model_id or "").strip().lower()


def model_matches_any_family(model_id: str, *families: str) -> bool:
    normalized_model = normalize_model_family_name(model_id)
    if not normalized_model:
        return False
    return any(str(family).strip().lower() in normalized_model for family in families if str(family).strip())


def _seeded_families() -> tuple[str, ...]:
    return WEAK_CODING_MODEL_FAMILIES


# Asked on every call, never copied. The owner of the live list (``policy_lists.live``) names itself when it loads;
# only that module can change the list, so in a process that never loaded it the seed is the live list.
_weak_coding_families: Callable[[], tuple[str, ...]] = _seeded_families


def read_weak_coding_families_from(source: Callable[[], tuple[str, ...]]) -> None:
    global _weak_coding_families
    _weak_coding_families = source


def is_weak_coding_model_family(model_id: str) -> bool:
    return model_matches_any_family(model_id, *_weak_coding_families())
