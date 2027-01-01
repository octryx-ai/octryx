"""Resolve installed record and lineage adapters once, never per hit or per ticket."""

from collections.abc import Mapping
from functools import cache
from types import MappingProxyType, ModuleType

from ... import service_extensions


@cache
def record_providers() -> Mapping[str, ModuleType]:
    return MappingProxyType(service_extensions("knowledge.records"))


@cache
def origin_providers() -> Mapping[str, ModuleType]:
    return MappingProxyType(service_extensions("knowledge.origin"))
