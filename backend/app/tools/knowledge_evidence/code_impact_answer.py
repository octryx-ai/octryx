"""The cited answer of ``knowledge_code_impact``: one shape for a server codebase and for files a client sent."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...services.knowledge.code.codebase import Codebase
from ...services.knowledge.retrieval.locator import SourceRefs, within_budget
from ...services.knowledge.sources.repository_snapshot.remote import repository_location_link

if TYPE_CHECKING:
    from ...services.knowledge.access.bindings import KnowledgeScope
    from ...services.knowledge.code.impact import ImpactItem
    from ...services.knowledge.code.service import CodeImpact

MAX_LOCATIONS_SHOWN = 8


def _impact_entry(
    item: ImpactItem, *, sources: SourceRefs, codebase: Codebase, workspace_id: str, blobs: Mapping[str, str]
) -> dict[str, Any]:
    shown = item.locations[:MAX_LOCATIONS_SHOWN]
    entry = {
        "kind": item.fact.relation,
        "fact": item.fact.fact,
        "version": item.fact.version,
        "reason": item.reason,
        "source": sources.ref(item.fact.citation),
        # path:line, the element found there
        "at": [f"{loc.path}:{loc.line} {loc.value}" for loc in shown],
        "more_locations": max(0, len(item.locations) - MAX_LOCATIONS_SHOWN),
    }
    if codebase.repository is not None:
        # The file at the commit, opened at the line: the host blob, else the platform viewer.
        entry["links"] = [
            repository_location_link(codebase.repository, workspace_id, loc.path, loc.line, blobs.get(loc.path))
            for loc in shown
        ]
    return entry


def code_impact_answer(
    result: CodeImpact, *, scope: KnowledgeScope, codebase: Codebase, blobs: Mapping[str, str] | None = None
) -> dict[str, Any]:
    # ``scope`` is the authorized scope the result was read with; ``blobs`` maps a path to its indexed host blob.
    sources = SourceRefs()
    impact_all = [
        _impact_entry(item, sources=sources, codebase=codebase, workspace_id=scope.primary.project_id,
                      blobs=blobs or {})
        for item in result.items
    ]
    impact = within_budget(impact_all, reserve=2500)
    answer: dict[str, Any] = {
        "state": result.state,
        "product": result.product,
        "from_version": result.from_version,
        "to_version": result.to_version,
        "codebase": codebase.kind,
        "commit": result.commit,
        # The Workspace whose change facts were joined: the session's own, or a bound library.
        "facts_workspace": scope.name_of(result.facts_workspace_id),
        "elements_scanned": result.elements_scanned,
        "facts_considered": result.facts_considered,
        "impacted_fact_count": len(impact_all),
        "impacted_facts_not_shown": len(impact_all) - len(impact),
        "impact": impact,
        # Cite a change by copying the cite_as of its source.
        "sources": sources.listing(),
    }
    if codebase.repository is not None:
        answer["repository"] = {"key": codebase.repository.connector_key, "url": codebase.repository.repository_url}
    return answer


__all__ = ["MAX_LOCATIONS_SHOWN", "code_impact_answer"]
