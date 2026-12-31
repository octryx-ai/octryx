"""Literal source mentions for Explore. A match asserts no identity or responsibility."""

from __future__ import annotations

import re

from sqlalchemy import and_, func, select

from ....models.project.knowledge_evidence import KnowledgeEvidenceSpan
from ..ingestion.spans import derive_evidence_key
from ..ledger.citations import resolve_citations
from ..ledger.current_reads import first_mentions, readable_spans
from .read import present, presented_citations
from .source_reads import PAGE_SIZE, source_page

_FOCUS = re.compile(r"mention-([0-9a-f-]{36})-(\d{1,7})-(\d{1,3})(?:-([0-9a-f-]{36}))?")


async def _hits(db, auth, term, revision, limit, offset):
    span = KnowledgeEvidenceSpan
    statement = first_mentions(auth, term)
    if revision:
        statement = statement.where(span.revision_id == revision)
    found = statement.subquery()
    # Count and page the bare matches first, so only the shown spans' texts are loaded and sorted.
    matches = (
        select(found.c.revision_id, found.c.ordinal, func.count().over().label("total"))
        .order_by(found.c.revision_id).offset(offset).limit(limit).subquery()
    )
    rows = await db.execute(
        select(span.id, span.revision_id, span.span_ordinal, span.text, matches.c.total)
        .join(matches, and_(span.revision_id == matches.c.revision_id, span.span_ordinal == matches.c.ordinal))
        .order_by(span.revision_id)
    )
    return rows.all()


async def add_mentions(db, auth, graph, query, focus, max_nodes, page=0):
    room = max_nodes - len(graph["nodes"])
    if not (query or focus.startswith("mention-")):
        return
    revision = None
    if focus:
        match = _FOCUS.fullmatch(focus)
        if not match:
            return
        anchor, start, length, revision = match.groups()
        statement = readable_spans(auth.project_id, auth.principal_keys)
        row = (await db.execute(statement.where(KnowledgeEvidenceSpan.id == anchor))).first()
        if not row or not 1 <= int(length) <= 500:
            return
        query = row.text[int(start):int(start) + int(length)]
        if len(query) != int(length) or not query.strip():
            return
        term_id = f"mention-{anchor}-{start}-{length}"
    limit = max(1, room - 1)
    rows = await _hits(db, auth, query, revision, limit, max(0, page - 1) * limit)
    if page:
        count = rows[0].total if rows else await db.scalar(select(func.count()).select_from(
            first_mentions(auth, query).subquery()
        ))
        graph["stats"].update({"matching_sources": count, "source_page": page, "source_page_size": limit,
                               "has_next_source_page": page * limit < count})
    if rows and room < 2:
        graph["stats"]["matching_sources"] = rows[0].total
        graph["truncated"] = True
        return
    if not rows:
        return
    cites = [(r.revision_id, r.span_ordinal, None) for r in rows]
    resolved = await presented_citations(db, auth, cites)
    term = None
    for row, cite in zip(rows, cites, strict=True):
        proof = resolved.get(cite)
        hit = re.search(re.escape(query), row.text, re.IGNORECASE)
        if not proof or not hit:
            continue
        if term is None:
            if not focus:
                term_id = f"mention-{row.id}-{hit.start()}-{len(query)}"
            term = _node(term_id, "SearchTerm", hit.group(), "", True)
            graph["nodes"].append(term)
        source_id = f"{term_id}-{row.revision_id}"
        snippet = " ".join(row.text[max(0, hit.start()-60):hit.end()+80].split())
        graph["nodes"].append(_node(source_id, "Source", proof["source_title"], snippet, False))
        term["degree"] += 1
        graph["edges"].append({
            "id": "e-" + source_id, "source": source_id, "target": term_id, "layer": "evidence",
            "edge_type": "mentions_text", "description": snippet, **proof, "citations": [proof],
        })
    if term:
        graph["state"] = "ok"
        graph["truncated"] |= rows[0].total > len(rows)
        graph["stats"]["matching_sources"] = rows[0].total


def _node(identifier, kind, label, description, matched):
    return {
        "id": identifier, "node_type": kind, "display_name": label, "description": description,
        "degree": 0 if matched else 1, "trust_level": "deterministic", "matched": matched, "layer": "evidence",
    }


async def source_map(db, auth, query, family, title, page):
    groups, group, total, page, cites = await source_page(db, auth, query, family, title, page)
    keys = tuple(derive_evidence_key(revision, ordinal) for revision, ordinal, _ in cites)
    resolved = await resolve_citations(db, auth.project_id, keys, principal_keys=auth.principal_keys)
    items = []
    for key in keys:
        if key not in resolved:
            continue
        evidence = resolved[key]
        text = evidence.text
        match = re.search(re.escape(query), text, re.IGNORECASE)
        if match:
            start, end = match.span()
            items.append({
                **present(evidence), "before": ("…" if start > 100 else "") + text[max(0, start-100):start],
                "match": match.group(), "after": text[end:end+150] + ("…" if len(text) > end+150 else ""),
            })
    return {"workspace_id": auth.project_id, "groups": groups, "family": group,
            "total": total, "page": page, "size": PAGE_SIZE, "items": items}
