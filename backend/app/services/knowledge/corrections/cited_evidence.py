"""Resolve evidence keys and links against current, readable workspace sources."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import KnowledgeSourceRevisionOrigin as Origin
from ....models.project.knowledge_parsing import KnowledgeSpanLocator as Locator
from ...answer_evidence.answer_blocks import answer_text_outside_code
from ...answer_evidence.urls import MARKDOWN_LINK, normalize_url, unique, urls_in_text
from ..access.authorization import AuthorizedWorkspace
from ..ledger.current_reads import Revision, Span, current_revisions, readable_spans

MAX_LINKS = 50
MAX_CITED_KEYS = 100
_MAX_RANKED_SPANS = 500
_KEY = re.compile(r"(?<!\w)[a-f0-9]{32}:[1-9][0-9]{0,9}(?!\w)")
# The fragments the platform writes itself (``source_url.line_link`` and ``page_link``).
_LINES = re.compile(r"L([0-9]{1,7})(?:-L([0-9]{1,7}))?")
_PAGE = re.compile(r"page=([0-9]{1,7})")
_ORIGINAL_WORKSPACE, _ORIGINAL_REVISION = 4, 9


@dataclass(frozen=True, slots=True)
class _Link:
    label: str
    target: str
    base: str

    @property
    def fragment(self) -> str:
        return urlsplit(self.target).fragment


def _links(text: str) -> list[_Link]:
    links = [_Link(label, target, base) for label, target in MARKDOWN_LINK.findall(text)
             if (base := normalize_url(target)) is not None]
    covered = {link.base for link in links}
    links += [_Link("", url, url) for url in unique(urls_in_text(text)) if url not in covered]
    return list(dict.fromkeys(links))[:MAX_LINKS]


async def _origins(db: AsyncSession, authorized: AuthorizedWorkspace, links: list[_Link]) -> list[tuple[str, str]]:
    spellings = {spelling.lower() for link in links
                 for spelling in (link.base, f"{link.base}/", link.target, link.target.partition("#")[0])}
    rows = await db.execute(
        select(Origin.revision_id, Origin.source_url).where(
            Origin.project_id == authorized.project_id,
            func.lower(Origin.source_url).in_(spellings),
            Origin.revision_id.in_(current_revisions(authorized.project_id, authorized.principal_keys)),
        )
    )
    return [(revision_id, source_url) for revision_id, source_url in rows]


def _within(fragment: str) -> list[ColumnElement[bool]]:
    if lines := _LINES.fullmatch(fragment):
        first = int(lines[1])
        return [Locator.line_start <= int(lines[2] or first), Locator.line_end >= first]
    if page := _PAGE.fullmatch(fragment):
        number = int(page[1])
        return [Locator.page_start <= number, func.coalesce(Locator.page_end, Locator.page_start) >= number]
    return []


def _cited_by(link: _Link, origins: list[tuple[str, str]], project_id: str) -> list[ColumnElement[bool]]:
    if link.base.startswith("/"):
        path = link.base.split("/")
        return [Revision.id == path[_ORIGINAL_REVISION]] if path[_ORIGINAL_WORKSPACE] == project_id else []
    # A fragment recorded with the source belongs to its address; any other one points into the source.
    whole = [revision_id for revision_id, url in origins if "#" in url and url == link.target]
    located = [revision_id for revision_id, url in origins if "#" not in url and normalize_url(url) == link.base]
    found = [Revision.id.in_(whole)] if whole else []
    return [*found, and_(Revision.id.in_(located), *_within(link.fragment))] if located else found


def _names_section(links: list[_Link], section_path: list[str] | None) -> bool:
    if not section_path:
        return False
    section = f"§ {section_path[-1]}".replace("[", "(").replace("]", ")")
    return any(section in link.label for link in links)


# The cited keys, literal ones first, then the sections the links name; ``only`` asks about a single key.
async def cited_evidence_keys(
    db: AsyncSession, authorized: AuthorizedWorkspace, answer: str, *, only: str | None = None
) -> list[str]:
    text = answer_text_outside_code(answer)
    literal, links = set(_KEY.findall(MARKDOWN_LINK.sub("", text))), _links(text)
    origins = await _origins(db, authorized, links) if links else []
    conditions = [condition for link in links for condition in _cited_by(link, origins, authorized.project_id)]
    if literal:
        conditions.append(Span.evidence_key.in_(literal))
    if not conditions:
        return []
    statement = (
        readable_spans(authorized.project_id, authorized.principal_keys)
        .with_only_columns(Span.evidence_key, Locator.section_path)
        .outerjoin(
            Locator,
            and_(Locator.revision_id == Span.revision_id, Locator.span_ordinal == Span.span_ordinal,
                 Locator.project_id == authorized.project_id),
        )
        .where(or_(*conditions))
        .order_by(case((Span.evidence_key.in_(literal), 0), else_=1), Span.revision_id, Span.span_ordinal)
        .limit(_MAX_RANKED_SPANS)
    )
    if only is not None:
        statement = statement.where(Span.evidence_key == only)
    rows = (await db.execute(statement)).all()
    ranked = sorted(rows, key=lambda row: (row[0] not in literal, not _names_section(links, row[1])))
    return [row[0] for row in ranked[:MAX_CITED_KEYS]]


# Credit links only on the statement where they occur, after checking the current source.
async def resolved_answer(db: AsyncSession, auth: AuthorizedWorkspace, answer: str, key: str) -> str:
    links = list(dict.fromkeys(match.group() for match in MARKDOWN_LINK.finditer(answer)))
    if len(links) > 12:
        return answer
    mapped = {}
    for link in links:
        if await cited_evidence_keys(db, auth, link, only=key):
            mapped[link] = f"[{key}]"
    return MARKDOWN_LINK.sub(lambda match: mapped.get(match.group(), match.group()), answer)


__all__ = ["cited_evidence_keys", "resolved_answer"]
