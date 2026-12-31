"""Read-only join of a published graph node, Git anchors and permission-checked Knowledge."""

from __future__ import annotations

import asyncio
from pathlib import Path

from octryx_code_intelligence.history import history_anchors
from octryx_knowledge.assessment import add_possible_withdrawals
from octryx_knowledge.code_decisions import anchor_for, decision_report
from octryx_knowledge.consolidation import current_day

from .code_intelligence.mirror import mirror_path
from .code_intelligence.repository import get_code_repository
from .code_intelligence.snapshot_history import snapshot_history, snapshot_revision
from .content_fencing.knowledge import fence_knowledge_result
from .knowledge.access.authorization import authorize_tool_workspace
from .knowledge.access.bindings import KnowledgeScope
from .knowledge.ledger.errors import EvidenceLedgerError
from .knowledge.ledger.reading import tail_window_keys
from .knowledge.retrieval.decision_followup import later_evidence
from .knowledge.retrieval.scoped import scoped_evidence, scoped_read
from .knowledge.runtime import get_evidence_runtime
from .knowledge.temporal.decision_evidence import decision_context, parse_day
from .project_resource_policy import require_repository_operation


async def _history(repo, node, graph):
    if graph.get("is_stale") or graph.get("staleness_state") == "stale" or node.get("is_stale"):
        return {"commits": [], "warnings": ["stale_graph"]}
    if snapshot_revision(repo):
        return await asyncio.to_thread(snapshot_history, repo, graph.get("commit_hash"), node.get("path"))
    root = mirror_path(repo)
    if not root or str(root) != repo.repo_root or not graph.get("commit_hash"):
        return {"commits": [], "warnings": ["no_versioned_mirror"]}
    selected = node if node.get("node_type") != "file" else {"path": node.get("path")}
    return await asyncio.to_thread(history_anchors, Path(root), graph["commit_hash"], selected)


def _queries(node, history):
    path = node.get("path") or ""
    symbol = node.get("name", "") if node.get("node_type") != "file" else ""
    refs = dict.fromkeys(key for c in history["commits"] for key in c["references"] if not key.startswith("#"))
    return list(refs)[:3] + ([f"{path} {symbol}".strip()[:480]] if path else [])


async def _extend_window(db, scope, owner, read, revision, window, center, tail, limits):
    if tail not in window:
        try:
            last_owner, end = await scoped_read(db, scope=scope, evidence_key=center, window=3)
        except EvidenceLedgerError:
            limits.append("tail_unverified")
            return False
        if last_owner != owner or not end.current or tail not in dict(end.passages):
            limits.append("tail_unverified")
            return False
        if end.first_span > read.last_span + 1:
            limits.append("read_window_gap")
        window.update((k, v) for k, v in end.passages if k.partition(":")[0] == revision)
    return True


async def _read_sources(db, scope, runtime, node, history, limits):
    anchors, passages, titles = {}, {}, {}
    seen = set()

    def candidate(hit):
        return not hit.repository and bool(anchor_for(node, history, title=hit.source_title or "", text=hit.text))

    for query in _queries(node, history):
        result = await scoped_evidence(
            db, scope=scope, runtime=runtime, query_text=query, limit=8, rerank_candidate=candidate
        )
        if len(result.evidence) >= result.limit:
            limits.append("search_limit")
        for scoped in result.evidence:
            hit = scoped.hit.evidence
            key = hit.evidence_key
            revision = key.partition(":")[0]
            if key in seen or revision in anchors or scoped.workspace_id != scope.primary.project_id:
                continue
            seen.add(key)
            if not candidate(hit):
                continue
            try:
                owner, read = await scoped_read(db, scope=scope, evidence_key=key, window=3)
            except EvidenceLedgerError:
                limits.append("unverified_hit")
                continue
            if owner != scoped.workspace_id or not read.current:
                limits.append("unverified_hit")
                continue
            window = {k: v for k, v in read.passages if k.partition(":")[0] == revision}
            if key not in window:
                continue
            link = anchor_for(node, history, title=read.source_title or "", text=window[key])
            if not link:
                continue
            tail_keys = await tail_window_keys(db, authorized=scope.primary, evidence_key=key)
            if not tail_keys or any(k.partition(":")[0] != revision for k in tail_keys):
                limits.append("tail_unverified")
                continue
            center, tail = tail_keys
            if not await _extend_window(db, scope, owner, read, revision, window, center, tail, limits):
                continue
            anchors[revision] = {
                "link": link,
                "source_title": (read.source_title or "")[:220],
                "workspace_id": owner,
                "anchor_key": key,
                "citation": read.citation,
            }
            passages.update(window)
            titles.update({k: (owner, read.source_title) for k in window})
            if len(anchors) >= 3:
                limits.append("revision_limit")
                return anchors, passages, titles
    return anchors, passages, titles


async def _explain(db, scope, repo, node, graph, params):
    observed = parse_day(params.get("observed_on")) or current_day()
    day = parse_day(params.get("as_of")) or observed
    history = await _history(repo, node, graph)
    cutoff = min(day, observed).isoformat()
    if any(c["date"] > cutoff for c in history["commits"]):
        history["warnings"].append("later_commits_excluded")
    history["commits"] = [c for c in history["commits"] if c["date"] <= cutoff]
    limits = ["primary_workspace_only", "bounded_passages", "bounded_file_history", *history["warnings"]]
    try:
        runtime = get_evidence_runtime()
    except EvidenceLedgerError as exc:
        return {"status": exc.state.value, "history": history, "coverage": {"complete": False, "limits": limits}}
    anchors, passages, titles = await _read_sources(db, scope, runtime, node, history, limits)
    context = decision_context(passages.items(), as_of=day, observed_on=observed)
    if context:
        extra, withdrawals = await later_evidence(
            db,
            scope=scope,
            runtime=runtime,
            products=None,
            version=None,
            context=context,
            passages=passages,
            titles=titles,
            as_of=day,
            observed_on=observed,
        )
        limits.extend(extra)
        add_possible_withdrawals(context["assessment"], withdrawals)
    result = decision_report(context, anchors, observed_on=observed, limits=limits)
    result["review_keys"] = (context or {}).get("review", {}).get("read_first", [])
    result.update(
        as_of=day.isoformat(),
        observed_on=observed.isoformat(),
        node_id=node["id"],
        repository_id=repo.id,
        graph_revision=graph.get("commit_hash"),
        history=history,
    )
    return fence_knowledge_result("knowledge_search", result)


async def enrich_impact(db, result, params, *, user_id, project_id, allowed_project_ids):
    if (
        not result.get("start_node")
        or not result.get("repository", {}).get("id")
        or params.get("include_decisions", True) is False
    ):
        return result
    if not user_id or not project_id:
        return {**result, "decision_context": {"status": "denied"}}
    try:
        authorized = await authorize_tool_workspace(
            db, user_id=str(user_id), project_id=project_id, allowed_project_ids=allowed_project_ids
        )
        repo = await get_code_repository(db, result["repository"]["id"])
        if repo.project_id != authorized.project_id or not repo.is_active:
            return {**result, "decision_context": {"status": "denied"}}
        require_repository_operation(repo, "read")
        context = await _explain(
            db, KnowledgeScope(authorized, ""), repo, result["start_node"], result["graph"], params
        )
    except EvidenceLedgerError as exc:
        context = {"status": exc.state.value, "coverage": {"complete": False}}
    return {**result, "decision_context": context}
