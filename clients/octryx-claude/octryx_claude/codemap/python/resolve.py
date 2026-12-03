"""Call resolution: `resolved` through the caller's import table, its own file or its class's C3 order (self, cls);
`name_only` and `ambiguous` when a bare name or a lookup has one or several candidates. Nothing is attached by guess."""

from __future__ import annotations

from typing import Any

from ..schema import symbol_id
from .frontend import OPAQUE_BASE
from .modules import Resolver

MAX_DEPTH = 16
RECEIVERS = frozenset({"self", "cls"})
OPAQUE = "?"
ROOT_CLASS = "object"  # last in every order and defines nothing the map maps


def top_level(record: dict[str, Any]) -> bool:
    return "." not in record["qualname"] and "@" not in record["id"]


class CallResolver:
    def __init__(self, resolver: Resolver, symbols: dict[str, dict[str, Any]]) -> None:
        self.resolver, self.symbols = resolver, symbols
        self.names: dict[str, list[str]] = {}
        self.orders: dict[str, list[str] | None] = {}
        for record in symbols.values():
            if top_level(record) and record["kind"] != "method":
                self.names.setdefault(record["name"], []).append(record["id"])
        for ids in self.names.values():
            ids.sort()

    def _bases(self, class_id: str) -> list[str]:
        record = self.symbols[class_id]
        found = []
        for index, base in enumerate(filter(None, record.get("bases", "").split(", "))):
            if base == ROOT_CLASS:
                continue
            target = self.resolver.symbol(self.resolver.chain(record["path"], "", base.split("."))) \
                if base != OPAQUE_BASE else None
            known = target if target and self.symbols[target]["kind"] == "class" else None
            found.append(known or f"{OPAQUE}{class_id}:{index}")
        return found

    # C3 linearization; a base the map cannot resolve stays in the order as an opaque entry.
    def order(self, class_id: str, depth: int = 0) -> list[str] | None:
        if class_id.startswith(OPAQUE):
            return [class_id]
        if class_id in self.orders:
            return self.orders[class_id]
        self.orders[class_id] = None
        bases = self._bases(class_id) if depth < MAX_DEPTH else None
        orders = [self.order(base, depth + 1) for base in bases] if bases is not None else [None]
        merged = _merge([*orders, bases]) if all(item is not None for item in orders) else None
        self.orders[class_id] = [class_id, *merged] if merged is not None else None
        return self.orders[class_id]

    def _defines(self, class_id: str, name: str) -> str | None:
        if class_id.startswith(OPAQUE):
            return None
        record = self.symbols[class_id]
        found = symbol_id(record["path"], f"{record['qualname']}.{name}")
        return found if found in self.symbols else None

    def method(self, class_id: str, name: str) -> tuple[str, str | None, list[str]] | None:
        order = self.order(class_id)
        if order is None:
            return None
        candidates = [found for entry in order if (found := self._defines(entry, name))]
        if not candidates:
            return None
        first = next(index for index, entry in enumerate(order) if self._defines(entry, name))
        if any(entry.startswith(OPAQUE) for entry in order[:first]):
            # A base the map cannot see comes first in the order and may define the method itself.
            return "ambiguous", None, candidates
        return "resolved", candidates[0], []

    def _receiver_call(self, caller: dict[str, Any], name: str) -> tuple[str, str | None, list[str]] | None:
        owner = symbol_id(caller["path"], caller["qualname"].rpartition(".")[0])
        if caller["kind"] != "method" or owner not in self.symbols:
            return None
        return self.method(owner, name)

    def _bound_call(self, path: str, scope: str, parts: list[str]) -> tuple[str, str | None, list[str]] | None:
        target = self.resolver.chain(path, scope, parts)
        if target is not None and target.candidates:
            found = [key for module in target.candidates
                     if target.qual and (key := symbol_id(module, target.qual)) in self.symbols]
            return ("ambiguous", None, found) if found else None
        callee = self.resolver.symbol(target)
        return ("resolved", callee, []) if callee else None

    def resolve(self, caller_id: str, line: int, text: str) -> dict[str, Any] | None:
        caller = self.symbols[caller_id]
        path, scope, parts = caller["path"], caller["qualname"], text.split(".")
        if parts[0] in RECEIVERS and len(parts) == 2 and not self.resolver.bound(path, scope, parts[0]):
            found = self._receiver_call(caller, parts[1])
        elif self.resolver.bound(path, scope, parts[0]):
            found = self._bound_call(path, scope, parts)
        elif len(parts) == 1 and self.names.get(parts[0]):
            candidates = self.names[parts[0]]
            found = ("ambiguous", None, candidates) if len(candidates) > 1 else ("name_only", candidates[0], [])
        else:
            found = None
        if found is None:
            return None
        resolution, callee, candidates = found
        record = {"caller": caller_id, "line": line, "text": text, "resolution": resolution, "callee": callee}
        return {**record, "candidates": list(candidates)} if resolution == "ambiguous" else record

    def reference(self, caller_id: str, text: str) -> str | None:
        caller = self.symbols[caller_id]
        return self.resolver.symbol(self.resolver.chain(caller["path"], caller["qualname"], text.split(".")))


def _merge(sequences: list[list[str]]) -> list[str] | None:
    pending = [list(item) for item in sequences if item]
    merged: list[str] = []
    while pending:
        head = next((item[0] for item in pending if not any(item[0] in other[1:] for other in pending)), None)
        if head is None:
            return None
        merged.append(head)
        pending = [rest for item in pending if (rest := item[1:] if item[0] == head else item)]
    return merged


__all__ = ["CallResolver", "top_level"]
