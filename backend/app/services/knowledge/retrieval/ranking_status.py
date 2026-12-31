"""How one answer was ordered: by the reranker, or by the fused lexical and vector ranks that replace it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

_RERANK_OK = "ok"
_NOT_CONFIGURED = "needs_configuration"
_UNKNOWN = "unknown"
RERANK_SKIPPED = "skipped"


class RankingPath(StrEnum):
    RERANKED = "reranked"
    # No reranker is configured or needed for these Workspaces.
    FUSED = "fused"
    # A reranker should have ranked this answer and did not, for every Workspace alike: the fused order stands in.
    FUSED_FALLBACK = "fused_fallback"
    NOT_RANKED = "not_ranked"


@dataclass(frozen=True, slots=True)
class RankingStatus:
    path: RankingPath
    # The rerank states other than ``ok`` behind a fused order, sorted.
    rerank_states: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path.value, "rerank_states": list(self.rerank_states)}


def ranking_status(workspace_states: Mapping[str, Mapping[str, str]]) -> RankingStatus:
    # A Workspace that did not answer carries only ``state`` and contributes no candidates.
    states = {modes.get("rerank", _UNKNOWN) for modes in workspace_states.values() if "state" not in modes}
    if not states:
        return RankingStatus(RankingPath.NOT_RANKED)
    if states == {_RERANK_OK}:
        return RankingStatus(RankingPath.RERANKED)
    path = RankingPath.FUSED if states <= {_NOT_CONFIGURED, RERANK_SKIPPED} else RankingPath.FUSED_FALLBACK
    return RankingStatus(path, tuple(sorted(states - {_RERANK_OK})))


__all__ = ["RERANK_SKIPPED", "RankingPath", "RankingStatus", "ranking_status"]
