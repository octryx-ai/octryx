"""Declarative extensions. Only the host may resolve credentials, grants and approval policies."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
_FIELD = re.compile(r"[A-Za-z0-9_$@:-]+(?:\.[A-Za-z0-9_$@:-]+)*")


def check_path(path: str):
    if not re.fullmatch(r"/[a-zA-Z0-9._~/-]*", path) or "//" in path or set(path.split("/")) & {".", ".."}:
        raise ValueError("Expected a relative API path")


@dataclass(frozen=True, slots=True)
class Operation:
    """A GET or a modifying HTTP operation. MCP exposure always needs an explicit opt-in."""

    key: str
    path: str
    method: str = "GET"
    mcp: bool = False
    summary: str = ""
    parameters: tuple[str, ...] = ()

    def __post_init__(self):
        check_path(self.path)
        if not _NAME.fullmatch(self.key) or self.method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError("Invalid operation name or method")
        if type(self.mcp) is not bool or len(self.summary) > 500:
            raise ValueError("Invalid operation metadata")
        if len(set(self.parameters)) != len(self.parameters) or any(not _NAME.fullmatch(p) for p in self.parameters):
            raise ValueError("Invalid query parameters")

    def definition(self):
        result = {"op_key": self.key, "path": self.path, "method": self.method}
        if self.summary:
            result["summary"] = self.summary
        if self.parameters:
            result["parameters"] = [{"name": name, "in": "query"} for name in self.parameters]
        return result


@dataclass(frozen=True, slots=True)
class KnowledgeFeed:
    operation: str
    id: str
    title: str
    version: str
    content: str
    url: str | None = None
    role: str | None = None

    def __post_init__(self):
        if not _NAME.fullmatch(self.operation):
            raise ValueError("Invalid Knowledge operation")
        for path in (self.id, self.title, self.version, self.content, self.url or "url"):
            if not _FIELD.fullmatch(path):
                raise ValueError("Expected a dotted record field")
        if self.role is not None and not _NAME.fullmatch(self.role):
            raise ValueError("Invalid Knowledge role")

    def config(self, key: str):
        mapping = {"id": self.id, "title": self.title, "version": self.version, "content": self.content}
        if self.url:
            mapping["url"] = self.url
        return {
            "connector_key": key.replace("_", "-"),
            "kind": "custom_rest",
            "scope": {
                "definition": key,
                "operation": self.operation,
                "role": self.role,
                "visibility": "restricted",
            },
            "mapping": mapping,
        }


@dataclass(frozen=True, slots=True)
class Events:
    """Map envelope fields only. Payloads cannot supply workspace, permissions or routing."""

    event_type: str
    external_id: str

    def __post_init__(self):
        if not _FIELD.fullmatch(self.event_type) or not _FIELD.fullmatch(self.external_id):
            raise ValueError("Invalid event fields")

    def normalize(self, payload: Mapping):
        def field(path, maximum):
            value = payload
            for part in path.split("."):
                value = value.get(part) if isinstance(value, Mapping) else None
            if type(value) not in (str, int) or not 0 < len(str(value).strip()) <= maximum:
                raise ValueError("Invalid event envelope")
            return str(value).strip()

        return {"event_type": field(self.event_type, 160), "external_id": field(self.external_id, 160)}
