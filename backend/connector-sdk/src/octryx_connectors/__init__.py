"""Public, dependency-free connector contract. No server imports or credentials."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from urllib.parse import urlsplit

from .capabilities import Events, KnowledgeFeed, Operation, check_path
from .provider import Extension, Provider

GROUP = "octryx.connectors"
API_VERSION = 1


@dataclass(frozen=True, slots=True)
class Item:
    key: str
    title: str
    status: str
    description: str = ""
    assignee: str = ""
    url: str = ""
    closed: bool = False

    def __post_init__(self):
        for field, size in (
            ("key", 220),
            ("title", 500),
            ("status", 120),
            ("description", 20000),
            ("assignee", 220),
            ("url", 2000),
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or len(value) > size or "\x00" in value:
                raise ValueError(f"Invalid item {field}")
            if field in {"key", "title", "status"} and not value.strip():
                raise ValueError(f"Missing item {field}")
        if self.key != self.key.strip() or type(self.closed) is not bool:
            raise ValueError("Invalid item key or closed flag")
        if self.url:
            parsed = urlsplit(self.url)
            if (
                parsed.scheme not in {"https", "http"}
                or not parsed.hostname
                or parsed.username is not None
                or "\\" in self.url
                or any(c.isspace() or not c.isprintable() for c in self.url)
            ):
                raise ValueError("Expected an HTTP or HTTPS item URL")


@dataclass(frozen=True, slots=True)
class WorkFeed:
    """The host runs an approved REST list operation. The package maps one visible record at a time."""

    operation: str
    convert: Callable[[Mapping[str, object]], Item]
    role: str | None = None
    path: str | None = None

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", self.operation) or not callable(self.convert):
            raise ValueError("Supply an operation key and a record converter")
        if self.path is not None:
            check_path(self.path)
        if self.role is not None and not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", self.role):
            raise ValueError("Invalid role")

    def items(self, records: Iterable[Mapping[str, object]]) -> list[Item]:
        mapped = {}
        for record in records:
            item = self.convert(record)
            if not isinstance(item, Item) or item.key in mapped:
                raise ValueError("Invalid connector result or duplicate item key")
            mapped[item.key] = item
        return list(mapped.values())


@dataclass(frozen=True, slots=True)
class Connector:
    key: str
    label: str
    version: str
    work: WorkFeed | None = None
    api_version: int = API_VERSION
    operations: tuple[Operation, ...] = ()
    knowledge: KnowledgeFeed | None = None
    events: Events | None = None

    def __post_init__(self):
        if type(self.api_version) is not int or self.api_version != API_VERSION:
            raise ValueError("Unsupported connector API")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", self.key) or self.key in {
            "platform",
            "jira",
            "servicenow",
            "custom_rest",
            "confluence",
            "bitbucket",
        }:
            raise ValueError("Use a lowercase connector key with letters, numbers and underscores")
        if not self.label.strip() or len(self.label) > 100 or not self.label.isprintable():
            raise ValueError("Invalid connector label")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", self.version) or len(self.version) > 16:
            raise ValueError("Supply a major.minor.patch version")
        if "__" in self.key or self.key.endswith("_"):
            raise ValueError("Ambiguous operation namespace")
        if not (self.work or self.operations or self.events):
            raise ValueError("Declare at least one capability")
        for feature, kind in ((self.work, WorkFeed), (self.knowledge, KnowledgeFeed), (self.events, Events)):
            if feature is not None and not isinstance(feature, kind):
                raise ValueError("Invalid connector capability")
        if not isinstance(self.operations, tuple) or any(not isinstance(op, Operation) for op in self.operations):
            raise ValueError("Expected a tuple of operations")
        by_key = {op.key: op for op in self.operations}
        if len(by_key) != len(self.operations):
            raise ValueError("Duplicate operation")
        if self.work and self.work.path and self.work.operation in by_key:
            if by_key[self.work.operation].path != self.work.path:
                raise ValueError("Inconsistent Work path")
        for feed in (self.work, self.knowledge):
            if feed and feed.operation in by_key and by_key[feed.operation].method != "GET":
                raise ValueError("Feeds require GET operations")
        if self.knowledge and self.knowledge.operation not in self.routes:
            raise ValueError("Declare the Knowledge read operation")
        if self.work and self.operations and self.work.operation not in self.routes:
            raise ValueError("Declare the Work read operation")

    @property
    def routes(self):
        routes = {op.key: op for op in self.operations}
        if self.work and self.work.path:
            routes.setdefault(self.work.operation, Operation(self.work.operation, self.work.path))
        return routes

    @property
    def capabilities(self):
        return tuple(
            name
            for name, present in (
                ("work", self.work),
                ("knowledge", self.knowledge),
                ("events", self.events),
                ("mcp", any(op.mcp for op in self.operations)),
                ("actions", any(op.method != "GET" for op in self.operations)),
                ("read", any(op.method == "GET" for op in self.routes.values())),
            )
            if present
        )

    def definition(self) -> dict:
        """A disabled template without a destination, grants or credentials."""
        if not self.routes:
            raise ValueError("No REST template provided")
        return {
            "key": self.key,
            "name": self.label,
            "is_active": False,
            "auth": {"scheme": "bearer"},
            "operations": [op.definition() for op in self.routes.values()],
            **({"connector_version": self.version} if self.operations or self.knowledge else {}),
        }


def discover(
    *, reserved: Iterable[str] = (), on_error: Callable[[str, str], None] | None = None
) -> dict[str, Connector]:
    """Reject collisions before imports. Hosts can report and isolate broken packages."""
    result = {}
    blocked = set(reserved)
    points = sorted(entry_points(group=GROUP), key=lambda p: p.name)
    counts = Counter(point.name for point in points)
    for point in points:
        reason = None
        if counts[point.name] > 1 or point.name in blocked:
            reason = "duplicate or reserved key"
        else:
            try:
                spec = point.load()
                if not isinstance(spec, Connector) or point.name != spec.key:
                    reason = "invalid connector manifest"
                else:
                    result[point.name] = spec
            except Exception:
                reason = "connector import failed"
        if reason:
            if on_error is None:
                raise ValueError(f"{point.name}: {reason}")
            on_error(point.name, reason)
    return result


__all__ = [
    "API_VERSION",
    "Connector",
    "Item",
    "WorkFeed",
    "KnowledgeFeed",
    "Operation",
    "Events",
    "Provider",
    "Extension",
    "discover",
]
