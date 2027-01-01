"""Bounded pointers from already-visible Knowledge passages to the current Workspace graph."""

from __future__ import annotations

import re

from sqlalchemy import func, or_, select

from ..models import CodeGraphNode, CodeGraphRepository, CodeGraphRun, CodeRepository, KnowledgeSourceConnector
from .project_resource_policy import repository_operation_policy

_TICKET = re.compile(r"^\s*\[?([A-Z][A-Z0-9]{1,9}-[1-9]\d{0,8})(?![\w-])")
_IDENT = re.compile(r"\b(?:[A-Za-z]\w{1,48}(?:_\w{2,50})+|[a-zA-Z]{2,30}[A-Z][a-z]{2,30}\w*)\b")


def _relevant(result, project):
    items = [item for item in result.evidence[:10] if item.workspace_id == project]
    scores = [getattr(item.hit, "relevance", None) for item in items]
    best = max((score for score in scores if isinstance(score, (float, int))), default=0)
    query = (getattr(result, "query_text", "") or "").casefold()
    for rank, (item, score) in enumerate(zip(items, scores, strict=True), 1):
        hit = item.hit.evidence
        ticket = _TICKET.match(hit.source_title or "")
        path = (hit.repository or {}).get("path")
        if (ticket and re.search(r"(?<![\w-])" + re.escape(ticket[1].casefold()) + r"(?![\w-])", query)) or (
            path and path.casefold() in query.split()
        ):
            yield item
        elif score is None or best <= 0:
            if rank <= 3:
                yield item
        elif score >= best * 0.2:
            yield item


def _anchors(result, project):
    paths, tickets, terms = {}, {}, {}
    for item in _relevant(result, project):
        hit = item.hit.evidence
        origin = hit.repository
        if origin:
            paths[(origin["repository_id"], origin["last_seen_commit"], origin["path"])] = hit.evidence_key
            continue
        match = _TICKET.match(hit.source_title or "")
        if match:
            tickets.setdefault(match[1], hit.evidence_key)
        for word in _IDENT.findall((hit.text or "")[:2400]):
            if len(terms) < 24:
                terms.setdefault(word.casefold(), hit.evidence_key)
    return paths, tickets, terms


async def code_candidates(db, project, result):
    paths, tickets, terms = _anchors(result, project)
    if not (paths or tickets or terms):
        return []
    repo, graph, run, source, node = (
        CodeRepository,
        CodeGraphRepository,
        CodeGraphRun,
        KnowledgeSourceConnector,
        CodeGraphNode,
    )
    linked = await db.execute(
        select(repo, run.id, run.commit_hash)
        .join(graph, graph.code_repository_id == repo.id)
        .join(run, run.id == graph.latest_run_id)
        .join(source, source.id == repo.config_json["central_source"]["connector_id"].as_string())
        .where(
            repo.is_active.is_(True),
            repo.project_id == project,
            repo.provider == "knowledge_snapshot",
            run.code_repository_id == repo.id,
            run.graph_repository_id == graph.id,
            run.status.in_(("ready", "completed")),
            run.is_stale.is_(False),
            source.project_id == project,
            source.state == "active",
            source.scope["head_commit"].as_string() == run.commit_hash,
        )
        .order_by(repo.id)
        .limit(16)
    )
    allowed = {rid: (r.id, sha) for r, rid, sha in linked if repository_operation_policy(r)["read"]}
    if not allowed:
        return []
    keys = node.node_metadata["ticket_keys"].as_string()
    conditions = [keys.contains(f"|{ticket}|", autoescape=True) for ticket in tickets]
    if paths:
        conditions.append(node.path.in_([p for _, _, p in paths]))
    if terms:
        conditions.append(func.lower(node.name).in_(terms.keys()))
    records = await db.scalars(
        select(node)
        .where(node.run_id.in_(allowed.keys()), node.is_current.is_(True), node.is_stale.is_(False), or_(*conditions))
        .order_by(node.path, node.id)
        .limit(120)
    )
    return _rank(records, allowed, paths, tickets, terms)


def _rank(records, allowed, paths, tickets, terms):
    ranked = {}
    for n in records:
        repo, sha = allowed[n.run_id]
        path = (repo, sha, n.path)
        keys = (n.node_metadata or {}).get("ticket_keys", "").split("|")
        matched = next((k for k in keys if k in tickets), None)
        if n.node_type == "file" and matched:
            rank, basis, key = 0, "commit_ticket", tickets[matched]
        elif n.node_type == "file" and path in paths:
            rank, basis, key = 1, "source_path", paths[path]
        elif n.name.casefold() in terms:
            rank, basis, key = 2, "identifier", terms[n.name.casefold()]
        else:
            continue
        if path not in ranked or rank < ranked[path][0]:
            ranked[path] = (
                rank,
                dict(repository=repo, node_id=n.id, path=n.path, basis=basis, evidence_key=key, commit=sha),
            )
    return [item for _, item in sorted(ranked.values(), key=lambda pair: (pair[0], pair[1]["path"]))[:5]]
