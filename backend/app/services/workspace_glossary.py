"""The words of a Workspace's glossary as stored and as a run snapshots them; depends on the models only."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Project, WorkflowRun

GLOSSARY_KEY = "glossary"
SNAPSHOT_KEY = "workspace_glossary"


def normalized(text: Any) -> str:
    return " ".join(re.findall(r"\w+", str(text or "").casefold()))


def entries_of(project: Project | None) -> list[dict[str, Any]]:
    stored = dict(dict(getattr(project, "config", None) or {}).get(GLOSSARY_KEY) or {})
    return [dict(entry) for entry in stored.get("entries") or [] if isinstance(entry, dict)]


def lookup(entries: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    padded = f" {normalized(text)} "
    return [entry for entry in entries
            if any(f" {normalized(word)} " in padded for word in [entry.get("term"), *(entry.get("synonyms") or [])]
                   if normalized(word))]


async def snapshot_glossary(db: AsyncSession, run: WorkflowRun) -> None:
    # Taken when the run starts: the run's checks and its agents read the words the Workspace had then.
    project = await db.get(Project, run.project_id) if run.project_id else None
    entries = [{"term": entry["term"], "synonyms": entry.get("synonyms") or [], "avoid": entry.get("avoid") or [],
                "definition": entry.get("definition") or ""} for entry in entries_of(project)]
    if entries:
        run.context = {**dict(run.context or {}), SNAPSHOT_KEY: entries}


def run_glossary(run: Any) -> list[dict[str, Any]]:
    return [dict(entry) for entry in dict(getattr(run, "context", None) or {}).get(SNAPSHOT_KEY) or []
            if isinstance(entry, dict)]


__all__ = ["GLOSSARY_KEY", "entries_of", "lookup", "normalized", "run_glossary", "snapshot_glossary"]
