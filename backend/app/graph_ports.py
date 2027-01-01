"""Host operations connecting source sync, evidence search and repository impact."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol


class ImpactEnricher(Protocol):
    async def __call__(self, db, result, params, *, user_id, project_id, allowed_project_ids) -> dict: ...


@dataclass(frozen=True)
class GraphPorts:
    after_knowledge_sync: Callable[[Any, str, Any], Awaitable[None]]
    code_candidates: Callable[[Any, str, Any], Awaitable[list]]
    enrich_impact: ImpactEnricher


_ports: GraphPorts | None = None


def bind_graph_ports(ports: GraphPorts) -> None:
    global _ports
    if _ports is not None and _ports != ports:
        raise RuntimeError("graph services already bound")
    _ports = ports


def graph_ports() -> GraphPorts:
    if _ports is None:
        raise RuntimeError("graph services have not been configured")
    return _ports
