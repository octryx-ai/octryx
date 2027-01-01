"""Literal ``fetch`` calls and Express routes in JavaScript and TypeScript source."""

from __future__ import annotations

from collections.abc import Iterator

from .contract_fetch_wrappers import forwarded_fetches
from .contract_model import METHODS, Evidence, Extraction, normalize_route, url_route
from .contract_script_tokens import Token, script_tokens

__all__ = ["script_contracts"]

_VERBS = {method.lower(): method for method in METHODS}
_END = Token("end", "", 0)


def script_contracts(text: str) -> Extraction:
    """Raise ValueError when the source cannot be read reliably."""
    source = _Script(script_tokens(text))
    evidence, unresolved = [], 0
    for item in (*source.calls(), *source.routes()):
        if item is None:
            unresolved += 1
        else:
            evidence.append(item)
    return Extraction(tuple(evidence), unresolved)


class _Script:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens

    def _at(self, index: int) -> Token:
        return self._tokens[index] if 0 <= index < len(self._tokens) else _END

    def _spells(self, index: int, *values: str) -> bool:
        return all(self._at(index + offset).value == value for offset, value in enumerate(values))

    def _uses(self, name: str) -> list[int]:
        """Return occurrences as a variable. A property of another object is a different name."""
        return [
            index
            for index, token in enumerate(self._tokens)
            if token.kind == "name" and token.value == name and self._at(index - 1).value != "."
        ]

    def calls(self) -> Iterator[Evidence | None]:
        uses = self._uses("fetch")
        # Any other use can rebind the global, for example an import, a parameter or an assignment.
        shadowed = any(self._at(i + 1).value != "(" or self._at(i - 1).value == "function" for i in uses)
        forwarded = (
            forwarded_fetches(self._tokens)
            if not shadowed and len(uses) == 1 and self._at(uses[0] + 2).kind == "name"
            else {}
        )
        for index in uses:
            if index in forwarded:
                yield from forwarded[index]
                continue
            if self._at(index + 1).value != "(":
                continue
            target = self._at(index + 2)
            found = url_route(target.parts, root_relative=True) if target.kind == "text" else None
            method = self._fetch_method(index + 3)
            if shadowed or found is None or method is None:
                yield None
            else:
                yield Evidence("consumer", method, found[0], self._at(index).line, found[1])

    def _fetch_method(self, index: int) -> str | None:
        """Read the options after the URL. Return None unless the method is certain."""
        if self._spells(index, ")") or self._spells(index, ",", ")"):
            return "GET"
        if not self._spells(index, ",", "{"):
            return None
        method, depth, index = "GET", 0, index + 1
        explicit = False
        while (token := self._at(index)) is not _END:
            if token.kind == "punct" and token.value in "{[(":
                depth += 1
            elif token.kind == "punct" and token.value in "}])":
                depth -= 1
                if not depth:
                    closed = self._spells(index + 1, ")") or self._spells(index + 1, ",", ")")
                    return method if closed else None
            if depth == 1 and token.value in ("{", ",") and token.kind == "punct":
                key = self._at(index + 1)
                if key.value in (".", "["):
                    return None
                if key.value == "method" or key.parts == ("method",):
                    value = self._at(index + 3)
                    literal = value.parts[0] if len(value.parts) == 1 else None
                    if (
                        explicit
                        or literal not in METHODS
                        or self._at(index + 2).value != ":"
                        or self._at(index + 4).value not in (",", "}")
                    ):
                        return None
                    method, explicit = literal, True
            index += 1
        return None

    def _imports_express(self) -> bool:
        def module(index: int) -> bool:
            return self._at(index).parts == ("express",)

        bound = 0
        for index in self._uses("express"):
            if self._at(index - 1).value == "import" and self._spells(index + 1, "from") and module(index + 2):
                bound += 1
            elif self._spells(index + 1, "=", "require", "(") and module(index + 4):
                bound += 1
            elif self._at(index + 1).value not in ("(", "."):
                return False
        return bound == 1

    def _owners(self) -> dict[str, bool]:
        """Return Express apps and routers, and whether their routes start at the server root."""
        owners = {}
        if not self._imports_express():
            return owners
        for index in self._uses("express"):
            typed = self._at(index - 3).value == ":"
            name = self._at(index - 4 if typed else index - 2)
            if name.kind != "name" or self._at(index - 1).value != "=":
                continue
            if self._spells(index + 1, "(", ")"):
                root = True
            elif self._spells(index + 1, ".", "Router", "("):
                root = False
            else:
                continue
            if self._bound_once(name.value):
                # An app passed as a later argument may be mounted below a path.
                mounted = any(self._at(use - 1).value == "," for use in self._uses(name.value))
                owners[name.value] = root and not mounted
        return owners

    def _bound_once(self, name: str) -> bool:
        assigned = 0
        for index in self._uses(name):
            if self._spells(index + 1, "=", ">") or self._is_parameter(index):
                return False
            assigned += self._at(index + 1).value == "=" and self._at(index + 2).value != "="
            assigned += self._spells(index + 1, ":") and self._spells(index + 3, "=")
            assigned += self._at(index - 1).value in ("function", "class", "import")
        return assigned == 1

    def _is_parameter(self, index: int) -> bool:
        if self._at(index - 1).value not in ("(", ",", "{") or self._at(index + 1).value == ".":
            return False
        depth = 0
        while (token := self._at(index)) is not _END:
            if token.kind == "punct" and token.value in "([{":
                depth += 1
            elif token.kind == "punct" and token.value in ")]}":
                depth -= 1
                if depth < 0 and token.value == ")":
                    return self._at(index + 1).value in ("{", ":") or self._spells(index + 1, "=", ">")
            index += 1
        return False

    def routes(self) -> Iterator[Evidence | None]:
        for owner, complete in self._owners().items():
            for index in self._uses(owner):
                verb = self._at(index + 2)
                if not self._spells(index + 1, ".") or verb.value not in _VERBS or not self._spells(index + 3, "("):
                    continue
                if self._spells(index + 5, ")"):
                    continue  # app.get("setting") reads a setting.
                path = self._at(index + 4)
                route = normalize_route(path.parts[0]) if len(path.parts) == 1 else None
                handler = self._handler(index + 5)
                if route is None or handler is None:
                    yield None
                else:
                    line = self._at(index).line
                    yield Evidence("provider", _VERBS[verb.value], route, line, complete, handler)

    def _handler(self, index: int) -> str | None:
        """Accept named middleware and a named handler. The last name is the handler."""
        name = None
        while self._spells(index, ",") and self._at(index + 1).kind == "name":
            name = self._at(index + 1).value
            index += 2
        return name if self._spells(index, ")") else None
