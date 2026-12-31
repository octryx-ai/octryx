"""Which revisions vector search can serve in full: every ledger span is indexed, visible to the reader and embedded in
the active space. Read from the index, because an applied embedding obligation does not say which space it filled."""

from __future__ import annotations

from collections.abc import Mapping

from ..access.authorization import AuthorizedWorkspace
from ..evidence_index.errors import EvidenceIndexContractError, EvidenceIndexError
from ..evidence_index.operations import COUNT_REVISION_VECTORS
from ..evidence_index.values import MAX_EXCLUDED_REVISIONS
from ..ledger.errors import EvidenceLedgerContractError, EvidenceStoreNotConfiguredError, EvidenceStoreUnavailableError
from ..runtime import EvidenceRuntime


async def fully_embedded_revisions(
    runtime: EvidenceRuntime, authorized: AuthorizedWorkspace, span_counts: Mapping[str, int]
) -> frozenset[str]:
    if not span_counts:
        return frozenset()
    if runtime.embedding is None:
        raise EvidenceStoreNotConfiguredError()
    revisions = sorted(span_counts)
    complete: set[str] = set()
    for start in range(0, len(revisions), MAX_EXCLUDED_REVISIONS):
        parameters = {
            "space": runtime.embedding.space.key,
            "revisions": revisions[start : start + MAX_EXCLUDED_REVISIONS],
            "principals": list(authorized.acl_keys),
        }
        for row in await _counts(runtime, authorized, parameters):
            revision_id = row["revision_id"]
            if row["total"] == row["searchable"] == span_counts.get(revision_id):
                complete.add(revision_id)
    return frozenset(complete)


async def _counts(runtime: EvidenceRuntime, authorized: AuthorizedWorkspace, parameters: dict) -> tuple[dict, ...]:
    failure: Exception
    try:
        return await runtime.runtime_client.run(authorized.workspace, COUNT_REVISION_VECTORS, parameters)
    except EvidenceIndexContractError:
        failure = EvidenceLedgerContractError()
    except EvidenceIndexError:
        failure = EvidenceStoreUnavailableError()
    # Raised outside the handlers so no index error is chained as context.
    raise failure


__all__ = ["fully_embedded_revisions"]
