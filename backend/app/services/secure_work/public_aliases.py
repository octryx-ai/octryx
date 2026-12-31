"""Public aliases supplied only by installed Work providers."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from app.connector_registry import provider_modules


def _declared(name: str) -> Iterator[Any]:
    for module in provider_modules("work_fields", point="work.fields").values():
        value = getattr(module, name, None)
        if value:
            yield value


def aliased(declaration: str, value: Any) -> dict[str, Any]:
    return {alias: value for alias in _declared(declaration)}


def given(payload: dict[str, Any], name: str, declaration: str) -> Any:
    # A request's field by its neutral name, else by an installed alias.
    if name in payload:
        return payload[name]
    return next((payload[alias] for alias in _declared(declaration) if alias in payload), None)


def public_reason(code: str | None) -> str | None:
    # The reason code clients of an installed provider know; the neutral code otherwise.
    return next((names[code] for names in _declared("REASON_ALIASES") if code in names), code)


def identifier_key_words() -> set[str]:
    return {word for words in _declared("IDENTIFIER_KEY_WORDS") for word in words}


__all__ = ["aliased", "given", "identifier_key_words", "public_reason"]
