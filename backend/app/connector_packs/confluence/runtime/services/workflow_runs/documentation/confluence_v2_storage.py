"""Storage body digests of the publish & prove path: exact bytes, and provider serialization equivalence."""

from __future__ import annotations

import hashlib
import json
from html.parser import HTMLParser
from typing import Any

from ...confluence_connector.storage import normalize_storage_content


def storage_digest(storage: str | None) -> str:
    return "sha256:" + hashlib.sha256(str(storage or "").encode("utf-8")).hexdigest()


def approved_body_digest(body: str) -> str:
    return storage_digest(normalize_storage_content(body))


class _StorageTokens(HTMLParser):
    VOID = frozenset({"br", "hr", "img", "input", "meta", "link", "wbr", "area", "base", "embed", "param",
                      "source", "track", "col"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tokens: list[Any] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tokens.append(("start", tag, attrs))

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.VOID:
            self.tokens.append(("end", tag))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        self.tokens.append(("text", data))

    def handle_comment(self, data: str) -> None:
        self.tokens.append(("comment", data))

    def handle_decl(self, decl: str) -> None:
        self.tokens.append(("declaration", decl))


def canonical_storage(storage: str | None) -> str:
    # Provider serialization equivalence only: text and attribute values stay exact.
    parser = _StorageTokens()
    parser.feed(str(storage or ""))
    parser.close()
    return json.dumps(parser.tokens, ensure_ascii=False, separators=(",", ":"))


def canonical_digest(storage: str | None) -> str:
    return storage_digest(canonical_storage(storage))
