"""Strict reading of caller-supplied contract declarations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .contract_model import METHODS, normalize_route

__all__ = ["DECLARATION_FIELDS", "ContractDeclaration", "DeclaredSide", "read_declaration"]

MAX_FIELD_CHARS = 4096
_SIDES = ("consumer", "provider")
_SIDE_PARTS = ("revision", "path", "line", "operation")
DECLARATION_FIELDS = frozenset(
    {"method", "route", *_SIDES, *(f"{side}_{part}" for side in _SIDES for part in _SIDE_PARTS)}
)


@dataclass(frozen=True, slots=True)
class DeclaredSide:
    side: str
    repository: str
    revision: str
    path: str
    line: int
    operation: str


@dataclass(frozen=True, slots=True)
class ContractDeclaration:
    method: str
    route: str
    consumer: DeclaredSide
    provider: DeclaredSide


def _text(row: Mapping, field: str) -> str:
    value = row[field]
    if not isinstance(value, str) or not value.strip() or "\x00" in value or len(value) > MAX_FIELD_CHARS:
        raise ValueError(f"{field} must be non-empty text")
    return value


def _side(row: Mapping, side: str) -> DeclaredSide:
    line = row[f"{side}_line"]
    if type(line) is not int or line < 1:
        raise ValueError(f"{side}_line must be a positive integer")
    return DeclaredSide(
        side=side,
        repository=_text(row, side),
        revision=_text(row, f"{side}_revision"),
        path=_text(row, f"{side}_path"),
        line=line,
        operation=_text(row, f"{side}_operation"),
    )


def read_declaration(row: object) -> ContractDeclaration:
    """Raise ValueError naming the field, never the supplied value."""
    if not isinstance(row, Mapping):
        raise ValueError("declaration must be a mapping")
    if missing := sorted(DECLARATION_FIELDS - row.keys()):
        raise ValueError(f"missing fields: {', '.join(missing)}")
    if len(row) != len(DECLARATION_FIELDS):
        raise ValueError("unknown fields")
    method = _text(row, "method")
    if method not in METHODS:
        raise ValueError("method must be an uppercase HTTP method")
    route = normalize_route(row["route"])
    if route is None:
        raise ValueError("route must be a supported absolute path")
    return ContractDeclaration(method, route, _side(row, "consumer"), _side(row, "provider"))
