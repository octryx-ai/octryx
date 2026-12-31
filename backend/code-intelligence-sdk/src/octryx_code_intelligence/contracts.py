"""Resolve declared HTTP contracts between repositories against evidence in both snapshots.

A declaration only selects endpoints. A link needs matching source evidence on each side.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from .contract_declarations import ContractDeclaration, DeclaredSide, read_declaration
from .contract_evidence import Site, attach_contract_evidence, contract_snapshot, read_sites
from .contract_model import normalize_route
from .snapshot import Link, Ref, Snapshot

__all__ = [
    "MAX_DECLARATIONS",
    "RELATION",
    "attach_contract_evidence",
    "contract_snapshot",
    "normalize_route",
    "resolve_contracts",
]

MAX_DECLARATIONS = 10_000
RELATION = "consumes"

_MESSAGES = {
    "same_repository": "consumer and provider must be different repositories",
    "snapshot_missing": "no snapshot was supplied for this repository",
    "revision_mismatch": "the supplied snapshot has another revision",
    "evidence_missing": "no HTTP evidence at the declared path and line",
    "operation_mismatch": "the evidence belongs to another operation",
    "method_mismatch": "the evidence uses another HTTP method",
    "path_incomplete": "the source does not show the complete path",
    "route_mismatch": "the evidence uses another path",
    "ambiguous": "more than one endpoint matches",
    "duplicate_declaration": "an earlier declaration already describes this contract",
}


class _UnverifiedError(Exception):
    def __init__(self, code: str, side: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.side = side


class _Repository:
    def __init__(self, snapshot: Snapshot) -> None:
        self.revision = snapshot.revision
        sites, self.malformed = read_sites(snapshot)
        self.located: dict[tuple[str, str, int], list[Site]] = defaultdict(list)
        self.providers: dict[tuple[str, str], int] = defaultdict(int)
        for site in sites:
            self.located[site.side, site.path, site.line].append(site)
            if site.side == "provider" and site.complete:
                self.providers[site.method, site.route] += 1


def _verify(repositories: Mapping[str, _Repository], contract: ContractDeclaration, declared: DeclaredSide) -> Site:
    side = declared.side
    repository = repositories.get(declared.repository)
    if repository is None:
        raise _UnverifiedError("snapshot_missing", side)
    if repository.revision != declared.revision:
        raise _UnverifiedError("revision_mismatch", side)
    sites = repository.located.get((side, declared.path, declared.line), [])
    # An incomplete path is reported before comparing it, since only its known suffix is available.
    for code, accepts in (
        ("evidence_missing", lambda site: True),
        ("operation_mismatch", lambda site: site.operation == declared.operation),
        ("method_mismatch", lambda site: site.method == contract.method),
        ("path_incomplete", lambda site: site.complete),
        ("route_mismatch", lambda site: site.route == contract.route),
    ):
        sites = [site for site in sites if accepts(site)]
        if not sites:
            raise _UnverifiedError(code, side)
    if len(sites) > 1 or (side == "provider" and repository.providers[contract.method, contract.route] > 1):
        raise _UnverifiedError("ambiguous", side)
    return sites[0]


def _warning(
    index: int, row: object, code: str, side: str | None = None, message: str | None = None
) -> dict[str, Any]:
    names = {}
    if isinstance(row, Mapping):
        names = {key: row[key] for key in ("consumer", "provider") if isinstance(row.get(key), str)}
    return {"code": code, "index": index, "side": side, "message": message or _MESSAGES[code], **names}


def resolve_contracts(
    snapshots: Iterable[Snapshot], declarations: Iterable[Mapping[str, Any]]
) -> tuple[list[Link], list[dict[str, Any]]]:
    """Return links for ``Workspace`` and one warning for each declaration that is not verified.

    Callers authorize the snapshots. Raises ValueError for two snapshots of one repository, as
    ``Workspace`` does, and for more than MAX_DECLARATIONS declarations.
    """
    repositories: dict[str, _Repository] = {}
    warnings: list[dict[str, Any]] = []
    for snapshot in snapshots:
        if snapshot.repository in repositories:
            raise ValueError("one revision per repository")
        repository = repositories[snapshot.repository] = _Repository(snapshot)
        if repository.malformed:
            warnings.append(
                {
                    "code": "invalid_evidence",
                    "repository": snapshot.repository,
                    "message": f"{repository.malformed} malformed evidence rows were ignored",
                }
            )

    verified: list[tuple[int, object, ContractDeclaration, Link]] = []
    rejected: list[dict[str, Any]] = []
    for index, row in enumerate(declarations):
        if index >= MAX_DECLARATIONS:
            raise ValueError("too many contract declarations")
        try:
            contract = read_declaration(row)
        except ValueError as error:
            rejected.append(_warning(index, row, "invalid_declaration", message=str(error)))
            continue
        try:
            if contract.consumer.repository == contract.provider.repository:
                raise _UnverifiedError("same_repository")
            source = _verify(repositories, contract, contract.consumer)
            target = _verify(repositories, contract, contract.provider)
        except _UnverifiedError as error:
            rejected.append(_warning(index, row, error.code, error.side))
            continue
        link = Link(
            Ref(contract.consumer.repository, contract.consumer.revision, source.node_id),
            Ref(contract.provider.repository, contract.provider.revision, target.node_id),
            RELATION,
            source.path,
            source.line,
        )
        verified.append((index, row, contract, link))

    # One call site reaches one provider. Path agreement alone cannot choose between two.
    targets: dict[tuple, set[Ref]] = defaultdict(set)
    for _, _, contract, link in verified:
        targets[link.source, link.line, contract.method, contract.route].add(link.target)
    links: list[Link] = []
    seen: set[tuple] = set()
    for index, row, contract, link in verified:
        call = (link.source, link.line, contract.method, contract.route)
        if len(targets[call]) > 1:
            rejected.append(_warning(index, row, "ambiguous", "provider"))
        elif call in seen:
            rejected.append(_warning(index, row, "duplicate_declaration"))
        else:
            seen.add(call)
            links.append(link)
    return links, [*warnings, *sorted(rejected, key=lambda item: item["index"])]
