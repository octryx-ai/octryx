"""Resolve ticket references only when the caller can also read Work in this workspace."""

import logging
from collections.abc import Collection, Iterable
from typing import NamedTuple
from urllib.parse import urlsplit

from octryx_code_intelligence.change_evidence import safe_subject
from octryx_code_intelligence.rationale import extract_rationale
from octryx_code_intelligence.source_resolution import (
    lookup_keys,
    matches_source,
    scoped_keys,
)
from sqlalchemy import func, or_, select

from app.connector_registry import provider_modules
from app.models import CodeRepository, WorkItem
from app.secret_text import redact_secret_text
from app.services.code_intelligence.evidence_origins import repository_origins
from app.services.code_intelligence.repository import can_read_repository
from app.services.secret_scan import contains_secret
from app.services.work_item_scope import work_scope_project_ids

logger = logging.getLogger(__name__)

MAX_DESCRIPTION_CHARS = 8000
MAX_REFERENCES = 100
MAX_LOOKUP_KEYS = 1000
MAX_CANDIDATES = 1000
MAX_REMOTE_TARGETS = MAX_REFERENCES


class Reference(NamedTuple):
    repository: str
    ticket: str


class Remote(NamedTuple):
    url: str
    provider: str


class Evidence(NamedTuple):
    link: tuple[str, str]  # The field of the insight that names the source, and its value.
    title: object
    description: object


NO_REMOTE = Remote("", "")


async def attach_work_evidence(
    db, user, workspace: str, insights: list[dict], *, repository_ids: Collection[str] | None = None
) -> bool:
    keys = _bounded_keys(_reference(row) for row in insights if row.get("ticket"))
    if not keys:
        return False
    allowed = await work_scope_project_ids(db, user)
    if allowed is not None and workspace not in allowed:
        return False
    remotes = await _remotes(db, workspace, {reference.repository for reference in keys} - {""}, repository_ids)
    matches = await _matching_items(db, workspace, keys, remotes)
    if matches is None:
        return True
    incomplete = False
    evidence = await _local_evidence(db, workspace, matches)
    if repository_ids is not None:
        unmatched = [reference for reference in keys if not matches[reference]]
        extra, incomplete = await _remote_evidence(db, user, workspace, unmatched, remotes)
        evidence.update(extra)
    _attach(insights, evidence)
    return incomplete


def _reference(row: dict) -> Reference:
    return Reference(row.get("repository") or "", row["ticket"])


def _bounded_keys(references: Iterable[Reference]) -> dict[Reference, set[str]]:
    found: dict[Reference, set[str]] = {}
    total: set[str] = set()
    for reference in dict.fromkeys(references):
        keys = set(lookup_keys(reference.ticket))
        if len(found) == MAX_REFERENCES or len(total | keys) > MAX_LOOKUP_KEYS:
            break
        if keys:
            found[reference] = keys
            total |= keys
    return found


async def _remotes(db, workspace: str, wanted: set[str], selected: Collection[str] | None) -> dict[str, Remote]:
    if selected is not None:
        wanted = set(selected)
    if not wanted:
        return {}
    rows = await db.scalars(
        select(CodeRepository).where(
            CodeRepository.project_id == workspace,
            CodeRepository.is_active.is_(True),
            CodeRepository.id.in_(sorted(wanted)),
        )
    )
    origins = await repository_origins(db, workspace, [row for row in rows if can_read_repository(row)])
    return {key: Remote(*value) for key, value in origins.items()}


async def items_named_by(
    db, workspace: str, references: Collection[Reference], remotes: dict[str, Remote]
) -> dict[Reference, list[str]] | None:
    # The work items each reference can name, or None when a limit leaves that open. The caller checks Work access.
    keys = _bounded_keys(references)
    if len(keys) < len(set(references)):
        return None
    return await _matching_items(db, workspace, keys, remotes)


async def _matching_items(
    db, workspace: str, keys: dict[Reference, set[str]], remotes: dict[str, Remote]
) -> dict[Reference, list[str]] | None:
    for ref, wanted in keys.items():
        if ref.ticket.startswith("#") and (origin := remotes.get(ref.repository)):
            wanted.update(scoped_keys(ref.ticket, remote_url=origin.url, provider=origin.provider))
    probes = set().union(*keys.values())
    condition = WorkItem.source_key.in_(sorted(probes))
    ids = {key for key in probes if len(key) == 32 and key.isalnum()}
    if ids:
        condition = or_(condition, WorkItem.source_id.in_(sorted(ids)))
    query = (
        select(
            WorkItem.id, WorkItem.source_key, WorkItem.source_type, WorkItem.source_instance,
            WorkItem.source_project_key, WorkItem.source_url,
        )
        .where(WorkItem.project_id == workspace, condition)
        .limit(MAX_CANDIDATES + 1)
    )
    candidates = list(await db.execute(query))
    if len(candidates) > MAX_CANDIDATES:
        logger.warning("Work evidence skipped: more than %d candidate work items", MAX_CANDIDATES)
        return None
    matches: dict[Reference, list[str]] = {}
    for reference, wanted in keys.items():
        remote = remotes.get(reference.repository, NO_REMOTE)
        matches[reference] = [
            item_id
            for item_id, key, source_type, instance, project_key, url in candidates
            if (key in wanted or ids.intersection(wanted)) and matches_source(
                reference.ticket, remote_url=remote.url, provider=remote.provider, source_key=key,
                source_type=source_type or "", source_instance=instance or "", source_project_key=project_key or "",
                source_url=url or "",
            )
        ]
    return matches


async def _local_evidence(db, workspace: str, matches: dict[Reference, list[str]]) -> dict[Reference, Evidence]:
    unique = {reference: items[0] for reference, items in matches.items() if len(items) == 1}
    if not unique:
        return {}
    # One character more than the limit shows that a description was cut.
    description = func.substr(WorkItem.description, 1, MAX_DESCRIPTION_CHARS + 1)
    query = select(WorkItem.id, WorkItem.title, description).where(
        WorkItem.project_id == workspace, WorkItem.id.in_(sorted(set(unique.values())))
    )
    items = {
        item_id: Evidence(("work_item_id", item_id), title, text) for item_id, title, text in await db.execute(query)
    }
    return {reference: items[item_id] for reference, item_id in unique.items() if item_id in items}


def _link(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None
            or "\\" in value or any(char.isspace() or not char.isprintable() for char in value) or _refuse(value)):
        raise ValueError("Invalid evidence link")
    return value


async def _remote_evidence(db, user, workspace, references, remotes):
    readers = provider_modules(point="code_intelligence.evidence")
    batches = {}
    incomplete = False
    for ref in references:
        remote = remotes.get(ref.repository)
        if not remote:
            continue
        matches = []
        try:
            for key, reader in readers.items():
                target = reader.locate(ref.ticket, remote, remotes.values())
                if target is not None:
                    hash(target)
                    matches.append((key, target))
        except Exception as error:  # An unresolved owner must never result in a speculative read.
            logger.warning("Evidence lookup unavailable: %s", type(error).__name__)
            incomplete = True
            continue
        if len(matches) != 1:
            incomplete |= bool(matches)
            continue
        key, target = matches[0]
        batch = batches.setdefault(key, {})
        if target not in batch and len(batch) >= MAX_REMOTE_TARGETS:
            incomplete = True
            continue
        batch.setdefault(target, []).append(ref)
    evidence = {}
    for key, batch in batches.items():
        try:
            found = await readers[key].read(db, user, workspace, set(batch))
            incomplete |= bool(getattr(found, "incomplete", False))
            for target, refs in batch.items():
                if issue := found.get(target):
                    link = _link(readers[key].source_url(target))
                    for ref in refs:
                        evidence[ref] = Evidence(("source_url", link), issue.get("title"), issue.get("description"))
        except Exception as error:  # A source outage must not suppress local change evidence.
            logger.warning("Remote evidence unavailable for %s: %s", key, type(error).__name__)
            incomplete = True
    return evidence, incomplete


def _attach(insights: list[dict], evidence: dict[Reference, Evidence]) -> None:
    sent: set[tuple[str, str]] = set()
    for row in insights:
        source = evidence.get(_reference(row)) if row.get("ticket") else None
        if source is None:
            continue
        field, value = source.link
        row[field] = value
        if not (label := safe_subject(source.title, refuse=_refuse)):
            continue
        row["work_item_title"] = label
        if row.get("kind") == "history" and source.link not in sent:
            sent.add(source.link)
            if excerpts := _rationale(source.description):
                row["rationale"] = excerpts


def _refuse(text: str) -> bool:
    return contains_secret(text) or redact_secret_text(text) != text.strip()


def _rationale(description: object) -> list[dict]:
    text = description if isinstance(description, str) else ""
    if len(text) > MAX_DESCRIPTION_CHARS:
        # Drop the cut line: a part of a secret may no longer look like one.
        text = text[:MAX_DESCRIPTION_CHARS].rpartition("\n")[0]
    # The whole text is checked first, because a quote can hold a harmless-looking part of a longer secret.
    if not text.strip() or _refuse(text):
        return []
    return extract_rationale(text, refuse=_refuse)
