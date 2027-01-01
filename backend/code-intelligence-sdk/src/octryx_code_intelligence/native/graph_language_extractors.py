"""Language-specific native Code Graph extractors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .graph_call_extractors import _extract_python_calls, _extract_regex_calls
from .graph_route_extractors import (
    _extract_express_routes,
    _extract_fastapi_routes,
    _extract_react_router_routes,
    _extract_spring_routes,
)
from .graph_symbol_extractors import extract_java_symbols, extract_python_symbols, extract_script_symbols


@dataclass(frozen=True)
class NativeLanguageExtractor:
    name: str
    languages: tuple[str, ...]
    symbol_extractor: Callable[[str, str, str], list[dict[str, Any]]]
    route_extractor: Callable[[str, str, dict[str, list[dict[str, Any]]]], list[dict[str, Any]]]
    call_extractor: Callable[[str, str, dict[str, dict[str, Any]]], list[dict[str, Any]]]

    def extract_symbols(self, *, relative_path: str, language: str, text: str) -> list[dict[str, Any]]:
        return self.symbol_extractor(relative_path, language, text)

    def extract_routes(
        self, *, relative_path: str, text: str, symbol_index: dict[str, list[dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        return self.route_extractor(relative_path, text, symbol_index)

    def extract_calls(
        self, *, relative_path: str, text: str, symbol_by_id: dict[str, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return self.call_extractor(relative_path, text, symbol_by_id)


def extract_symbols(*, relative_path: str, language: str, text: str) -> list[dict[str, Any]]:
    extractor = get_native_language_extractor(language)
    return extractor.extract_symbols(relative_path=relative_path, language=language, text=text) if extractor else []


def extract_routes(
    *,
    relative_path: str,
    language: str,
    text: str,
    symbol_index: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    extractor = get_native_language_extractor(language)
    if not extractor:
        return []
    return extractor.extract_routes(relative_path=relative_path, text=text, symbol_index=symbol_index)


def extract_calls(
    *, relative_path: str, language: str, text: str, symbol_by_id: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    extractor = get_native_language_extractor(language)
    if not extractor:
        return []
    return extractor.extract_calls(relative_path=relative_path, text=text, symbol_by_id=symbol_by_id)


def _python_symbol_adapter(relative_path: str, _language: str, text: str) -> list[dict[str, Any]]:
    return extract_python_symbols(relative_path=relative_path, text=text)


def _script_symbol_adapter(relative_path: str, language: str, text: str) -> list[dict[str, Any]]:
    return extract_script_symbols(relative_path=relative_path, language=language, text=text)


def _java_symbol_adapter(relative_path: str, _language: str, text: str) -> list[dict[str, Any]]:
    return extract_java_symbols(relative_path=relative_path, text=text)


def _python_route_adapter(
    relative_path: str, text: str, symbol_index: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    return _extract_fastapi_routes(relative_path=relative_path, text=text, symbol_index=symbol_index)


def _script_route_adapter(
    relative_path: str, text: str, symbol_index: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    return [
        *_extract_express_routes(relative_path=relative_path, text=text, symbol_index=symbol_index),
        *_extract_react_router_routes(relative_path=relative_path, text=text, symbol_index=symbol_index),
    ]


def _java_route_adapter(
    relative_path: str, text: str, symbol_index: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    return _extract_spring_routes(relative_path=relative_path, text=text, symbol_index=symbol_index)


def _python_call_adapter(
    relative_path: str, text: str, symbol_by_id: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    return _extract_python_calls(relative_path=relative_path, text=text, symbol_by_id=symbol_by_id)


def _regex_call_adapter(language: str) -> Callable[[str, str, dict[str, dict[str, Any]]], list[dict[str, Any]]]:
    def _adapter(relative_path: str, text: str, symbol_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return _extract_regex_calls(
            relative_path=relative_path, text=text, symbol_by_id=symbol_by_id, language=language
        )

    return _adapter


NATIVE_LANGUAGE_EXTRACTORS = (
    NativeLanguageExtractor(
        name="python_ast_fastapi",
        languages=("python",),
        symbol_extractor=_python_symbol_adapter,
        route_extractor=_python_route_adapter,
        call_extractor=_python_call_adapter,
    ),
    NativeLanguageExtractor(
        name="typescript_regex_express",
        languages=("typescript",),
        symbol_extractor=_script_symbol_adapter,
        route_extractor=_script_route_adapter,
        call_extractor=_regex_call_adapter("typescript"),
    ),
    NativeLanguageExtractor(
        name="javascript_regex_express",
        languages=("javascript",),
        symbol_extractor=_script_symbol_adapter,
        route_extractor=_script_route_adapter,
        call_extractor=_regex_call_adapter("javascript"),
    ),
    NativeLanguageExtractor(
        name="java_tree_sitter_spring",
        languages=("java",),
        symbol_extractor=_java_symbol_adapter,
        route_extractor=_java_route_adapter,
        call_extractor=_regex_call_adapter("java"),
    ),
)
NATIVE_LANGUAGE_EXTRACTOR_BY_LANGUAGE = {
    language: extractor for extractor in NATIVE_LANGUAGE_EXTRACTORS for language in extractor.languages
}


def get_native_language_extractor(language: str) -> NativeLanguageExtractor | None:
    return NATIVE_LANGUAGE_EXTRACTOR_BY_LANGUAGE.get(str(language or "").strip())


def list_native_language_extractors() -> list[dict[str, Any]]:
    return [
        {
            "name": extractor.name,
            "languages": list(extractor.languages),
        }
        for extractor in NATIVE_LANGUAGE_EXTRACTORS
    ]


__all__ = [
    "NativeLanguageExtractor",
    "extract_calls",
    "extract_routes",
    "extract_symbols",
    "get_native_language_extractor",
    "list_native_language_extractors",
]
