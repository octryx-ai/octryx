"""Connect an indexed pipeline to a manifest only when both checked-out files match their indexed digests."""

from __future__ import annotations

import asyncio
from collections import Counter
from pathlib import PurePosixPath

from octryx_code_intelligence import Link, Ref
from octryx_code_intelligence.manifest_contracts import manifest_link, manifest_updates, remote_identity
from sqlalchemy import select

from app.models import CodeRepository
from app.services.code_intelligence.contract_sources import load_verified_sources

_MAX_FILES = 32


def _files(snapshot):
    return {
        n["path"]: Ref(snapshot.repository, snapshot.revision, n["id"])
        for n in snapshot.as_dict()["nodes"] if n["node_type"] == "file" and n.get("path")
    }


def _candidates(scripts, targets):
    found = []
    for source, text in scripts.items():
        for repository, url in targets.items():
            if source.repository == repository:
                continue
            updates = manifest_updates(text, url)
            for path in sorted({u.path for u in updates}):
                found.append((source, repository, path, updates))
                if len(found) >= _MAX_FILES:
                    return found
    return found


async def manifest_links(db, scope, snapshots) -> tuple[Link, ...]:
    if len(snapshots) < 2:
        return ()
    files = {s.repository: _files(s) for s in snapshots}
    scripts = {}
    paths = {}
    for graph in scope.published:
        index = files[graph.repository_id]
        selected = sorted(p for p in index if PurePosixPath(p).name.split("-")[0] == "Jenkinsfile")
        if selected:
            texts = await load_verified_sources(db, scope, graph, selected[:_MAX_FILES - len(scripts)])
            for path, text in texts.items():
                scripts[index[path]] = text
                paths[index[path]] = path
        if len(scripts) >= _MAX_FILES:
            break
    if not scripts:
        return ()
    repo = CodeRepository
    rows = await db.execute(select(repo.id, repo.remote_url).where(
        repo.project_id == scope.workspace_id, repo.is_active.is_(True), repo.id.in_(list(files)),
    ))
    urls = {key: url for key, url in rows if url and remote_identity(url)}
    counts = Counter(remote_identity(url) for url in urls.values())
    targets = {key: url for key, url in urls.items() if counts[remote_identity(url)] == 1}
    candidates = await asyncio.to_thread(_candidates, scripts, targets)
    links = []
    for graph in scope.published:
        repo_id = graph.repository_id
        matches = [(s, p, u) for s, r, p, u in candidates if r == repo_id and p in files[r]]
        if not matches:
            continue
        texts = await load_verified_sources(db, scope, graph, {p for _, p, _ in matches})
        for source, path, updates in matches:
            link = manifest_link(source, files[repo_id][path], paths[source], updates, path, texts.get(path, ""))
            if link:
                links.append(link)
    return tuple(links)
