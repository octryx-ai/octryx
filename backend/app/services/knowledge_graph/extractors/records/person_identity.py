"""Which person a source record names: account identifiers decide, a shared name alone never overrides them."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .....models import KnowledgeGraphAlias, KnowledgeGraphNode
from ...identity import ORIGIN_AUTOMATIC, are_separated, current_node, merge_nodes
from ...store import normalize_alias, resolve_node_by_alias
from ..common import slugify

_PERSON = "person"
_EMAIL = "email"
_USERNAME = "username"
_NAME = "name"


@dataclass(frozen=True)
class PersonIdentifiers:
    display_name: str
    usernames: frozenset[str]
    emails: frozenset[str]
    names: tuple[str, ...]

    @classmethod
    def of(
        cls, display_name: str, usernames: Iterable[Any], emails: Iterable[Any], names: Iterable[Any] = ()
    ) -> PersonIdentifiers:
        accounts = {normalize_alias(value) for value in [*usernames, *emails]} - {""}
        mails = frozenset(value for value in accounts if "@" in value)
        ordered = [normalize_alias(value) for value in (display_name, *names)]
        return cls(
            display_name=display_name, usernames=frozenset(accounts - mails), emails=mails,
            names=tuple(value for value in dict.fromkeys(ordered) if value and value not in accounts),
        )

    @property
    def accounts(self) -> frozenset[str]:
        return self.usernames | self.emails


@dataclass(frozen=True)
class PersonMatch:

    node: KnowledgeGraphNode | None
    node_key: str
    matched_alias: str
    introduced: frozenset[str]


@dataclass(frozen=True)
class _Candidate:
    node: KnowledgeGraphNode
    signal: str
    alias: str
    usernames: frozenset[str]
    emails: frozenset[str]


async def _candidate(
    db: AsyncSession, node: KnowledgeGraphNode | None, alias: str, signal: str
) -> _Candidate | None:
    if node is None or node.node_type != _PERSON or node.status != "active":
        return None
    rows = await db.execute(select(KnowledgeGraphAlias).where(KnowledgeGraphAlias.node_id == node.id))
    aliases = {row.normalized_alias: row.alias_type for row in rows.scalars().all()}
    if (
        signal == _USERNAME
        and aliases.get(alias) != _USERNAME
        and alias == node.node_key
        and alias != normalize_alias(node.display_name)
    ):
        # A key is a slug of the name ("jo-doe"), not an account the person is known to have.
        signal = _NAME
    return _Candidate(
        node=node, signal=signal, alias=alias,
        usernames=frozenset(value for value, kind in aliases.items() if kind == _USERNAME),
        emails=frozenset(value for value in aliases if "@" in value),
    )


def _contradicts(candidate: _Candidate, usernames: frozenset[str], emails: frozenset[str]) -> bool:
    if candidate.emails and emails:
        return candidate.emails.isdisjoint(emails)
    if candidate.usernames and usernames:
        return candidate.usernames.isdisjoint(usernames)
    return False


async def _name_is_shared(db: AsyncSession, project_id: str | None, name: str) -> bool:
    scope = (
        KnowledgeGraphNode.project_id.is_(None) if project_id is None else KnowledgeGraphNode.project_id == project_id
    )
    stmt = select(func.count()).select_from(KnowledgeGraphNode).where(
        scope, KnowledgeGraphNode.node_type == _PERSON, KnowledgeGraphNode.status == "active",
        func.lower(KnowledgeGraphNode.display_name) == name,
    )
    return int((await db.execute(stmt)).scalar_one()) > 1


async def _person_by_key(db: AsyncSession, project_id: str | None, node_key: str) -> KnowledgeGraphNode | None:
    scope = (
        KnowledgeGraphNode.project_id.is_(None) if project_id is None else KnowledgeGraphNode.project_id == project_id
    )
    stmt = select(KnowledgeGraphNode).where(
        scope, KnowledgeGraphNode.node_type == _PERSON, KnowledgeGraphNode.node_key == node_key
    )
    return (await db.execute(stmt)).scalars().first()


async def _new_person_match(
    db: AsyncSession, project_id: str | None, person: PersonIdentifiers
) -> tuple[KnowledgeGraphNode | None, str]:
    base = slugify(person.display_name)
    if await _person_by_key(db, project_id, base) is None:
        return None, base
    account = min(person.emails or person.usernames, default="")
    suffix = hashlib.sha256(account.encode()).hexdigest()[:12] if account else "unattributed"
    key = f"{base}-{suffix}"
    return await current_node(db, await _person_by_key(db, project_id, key)), key


async def _candidates(
    db: AsyncSession, project_id: str | None, person: PersonIdentifiers
) -> tuple[list[_Candidate], frozenset[str]]:
    found: list[_Candidate] = []
    introduced: set[str] = set()
    signals = [(value, _EMAIL) for value in sorted(person.emails)]
    signals += [(value, _USERNAME) for value in sorted(person.usernames)]
    signals += [(value, _NAME) for value in person.names]
    for alias, signal in signals:
        node = await resolve_node_by_alias(db, project_id=project_id, alias=alias)
        candidate = await _candidate(db, node, alias, signal)
        if candidate is not None:
            found.append(candidate)
        elif signal != _NAME:
            introduced.add(alias)
    if not found and person.names:
        # The name can be the alias of an entity of another type; the person then still has the key of that name.
        node = await _person_by_key(db, project_id, slugify(person.display_name))
        candidate = await _candidate(db, await current_node(db, node), person.names[0], _NAME)
        found = [candidate] if candidate is not None else []
    rank = {_EMAIL: 0, _USERNAME: 1, _NAME: 2}
    return sorted(found, key=lambda item: rank[item.signal]), frozenset(introduced)


async def _linked(
    db: AsyncSession, project_id: str | None, person: PersonIdentifiers, primary: _Candidate,
    candidates: list[_Candidate], source_ref: str | None,
) -> KnowledgeGraphNode:
    usernames, emails = person.usernames | primary.usernames, person.emails | primary.emails
    same = {primary.node.id: primary}
    for other in candidates:
        if other.node.id in same or _contradicts(other, usernames, emails):
            continue
        if any(are_separated(other.node, item.node) for item in same.values()):
            continue
        if other.signal == _NAME and await _name_is_shared(db, project_id, other.alias):
            continue
        same[other.node.id] = other
        usernames, emails = usernames | other.usernames, emails | other.emails
    ordered = sorted(same.values(), key=lambda item: (item.node.created_at is None, item.node.created_at, item.node.id))
    keep = ordered[0]
    for other in ordered[1:]:
        evidence = {
            "kind": "identifiers_named_together", "source_ref": source_ref,
            "signals": sorted({keep.signal, other.signal}), "identifiers": sorted({keep.alias, other.alias}),
        }
        await merge_nodes(
            db, keep_node_id=keep.node.id, merge_node_id=other.node.id, origin=ORIGIN_AUTOMATIC, evidence=evidence
        )
    return keep.node


async def match_person(
    db: AsyncSession, *, project_id: str | None, person: PersonIdentifiers, source_ref: str | None
) -> PersonMatch:
    candidates, introduced = await _candidates(db, project_id, person)
    primary = candidates[0] if candidates else None
    if primary is not None and primary.signal == _NAME and (
        _contradicts(primary, person.usernames, person.emails)
        or await _name_is_shared(db, project_id, primary.alias)
    ):
        primary = None
    if primary is None:
        node, node_key = await _new_person_match(db, project_id, person)
        alias = min(person.accounts, default=person.names[0] if person.names else node_key)
        return PersonMatch(node, node.node_key if node is not None else node_key, alias, introduced)
    node = await _linked(db, project_id, person, primary, candidates, source_ref)
    return PersonMatch(node, node.node_key, primary.alias, introduced)


async def record_accounts(db: AsyncSession, node: KnowledgeGraphNode, person: PersonIdentifiers) -> None:
    if not person.accounts:
        return
    rows = await db.execute(
        select(KnowledgeGraphAlias).where(
            KnowledgeGraphAlias.node_id == node.id, KnowledgeGraphAlias.normalized_alias.in_(person.accounts)
        )
    )
    for alias in rows.scalars().all():
        alias.alias_type = _EMAIL if alias.normalized_alias in person.emails else _USERNAME
    await db.flush()
