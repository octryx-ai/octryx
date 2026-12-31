"""Contributions of trusted, bundled Python providers. Targets are loaded only by their consumer."""

import re
from dataclasses import dataclass, replace
from importlib import import_module
from typing import Any


@dataclass(frozen=True, slots=True)
class Extension:
    """A versioned SDK contract implemented by a module inside the declaring package."""

    point: str
    module: str
    version: int = 1

    def __post_init__(self):
        if not isinstance(self.point, str) or not re.fullmatch(r"[a-z][a-z0-9_]*[.][a-z][a-z0-9_]*", self.point):
            raise ValueError("Expected sdk.capability")
        if not isinstance(self.module, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", self.module):
            raise ValueError("Expected a package-local module")
        if type(self.version) is not int or self.version < 1:
            raise ValueError("Expected a positive contract version")


@dataclass(frozen=True, slots=True)
class Provider:
    key: str
    label: str
    order: int = 1000
    descriptor_order: int = 1000
    knowledge_order: int = 1000
    preset: str = ""
    descriptor: str = ""
    service_only: bool = False
    connection_test: str = ""
    session_test: bool = False
    ledger: tuple[str, ...] = ()
    work: tuple[str, str] | None = None
    knowledge: str = ""
    events: str = ""
    # Stable order in the tool offer, public name, Python target.
    tools: tuple[tuple[int, str, str], ...] = ()
    mcp: tuple[str, ...] = ()
    registration: str = ""
    api_version: int = 1
    workflow_actions: str = ""
    normalizers: tuple[tuple[str, str], ...] = ()
    requires_any: tuple[str, ...] = ()
    workspace_tool: str = ""
    scopes: str = ""
    scope_key: str = ""
    knowledge_field: str = ""
    ticket_field: str = ""
    repository: bool = False
    repository_host: str = ""
    auth_fields: str = ""
    validate_auth: str = ""
    validate_field: str = ""
    poll: tuple[str, str, str] | None = None
    reporter: str = ""
    workflow_sources: str = ""
    ledger_registration: str = ""
    admin_router: str = ""
    work_router: str = ""
    definitions: tuple[int, str] | None = None
    governed_read: tuple[str, str] | None = None

    tool_requires_any: tuple[tuple[str, tuple[str, ...]], ...] = ()

    extensions: tuple[Extension, ...] = ()

    def extension(self, point: str, version: int = 1) -> str | None:
        if type(version) is not int or version < 1:
            raise ValueError("Invalid contract version")
        return next((entry.module for entry in self.extensions
                     if entry.point == point and entry.version == version), None)

    def for_installation(self, installed: set[str]) -> "Provider":
        missing = {name for name, options in self.tool_requires_any if installed.isdisjoint(options)}
        if not missing:
            return self
        return replace(
            self,
            tools=tuple(t for t in self.tools if t[1] not in missing),
            mcp=tuple(name for name in self.mcp if name not in missing),
            normalizers=tuple(row for row in self.normalizers if row[0] not in missing),
            governed_read=None if self.governed_read and self.governed_read[0] in missing else self.governed_read,
            tool_requires_any=tuple(row for row in self.tool_requires_any if row[0] not in missing),
        )

    def __post_init__(self):
        if not isinstance(self.extensions, tuple) or not all(isinstance(item, Extension) for item in self.extensions):
            raise ValueError("Invalid provider extensions")
        if len({(item.point, item.version) for item in self.extensions}) != len(self.extensions):
            raise ValueError("Duplicate extension contract")
        if self.api_version != 1 or not self.key.isidentifier() or not self.label.strip():
            raise ValueError("Invalid provider manifest")
        names = {name for _, name, _ in self.tools}
        if len(dict(self.tool_requires_any)) != len(self.tool_requires_any) or any(
            name not in names or not options or any(not key.isidentifier() for key in options)
            for name, options in self.tool_requires_any
        ):
            raise ValueError("Invalid tool dependencies")
        if len(names) != len(self.tools) or not set(self.mcp) <= names:
            raise ValueError("Invalid tool ownership")
        if self.governed_read and self.governed_read[0] not in names:
            raise ValueError("Only the owner can register a governed read")
        if any(name not in names for name, _ in self.normalizers):
            raise ValueError("Only the owner can normalize tool parameters")
        for target in (
            *(target for _, target in self.normalizers),
            self.preset,
            self.descriptor,
            self.knowledge,
            self.events,
            self.registration,
            self.workflow_actions,
            self.workspace_tool,
            self.scopes,
            self.repository_host,
            self.auth_fields,
            self.validate_auth,
            self.validate_field,
            self.reporter,
            *([self.poll[2]] if self.poll else []),
            self.workflow_sources,
            self.ledger_registration,
            self.admin_router,
            self.work_router,
            *([self.definitions[1]] if self.definitions else []),
            *([self.governed_read[1]] if self.governed_read else []),
            *(t for _, _, t in self.tools),
            *([self.work[1]] if self.work else []),
        ):
            if target:
                module, _, attr = target.partition(":")
                if not attr.isidentifier() or not all(part.isidentifier() for part in module.split(".")):
                    raise ValueError("Invalid provider target")


def resolve(target: str) -> Any:
    module, _, attr = target.partition(":")
    return getattr(import_module(module), attr)


__all__ = ["Extension", "Provider", "resolve"]
