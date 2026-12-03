"""A Workspace's glossary, edited by a Workspace admin: terms resolve by a normalized lookup, never by a model, and a
mapping to a source's field is used only once the data has it."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, Project, WorkflowRun
from ...time_utils import utc_now

GLOSSARY_KEY = "glossary"
SNAPSHOT_KEY = "workspace_glossary"
AUDIT_ACTION = "workspace_glossary_changed"
MAX_ENTRIES = 200
MAX_WORDS = 20
MAX_TERM = 80
MAX_DEFINITION = 500
MAPPABLE_FIELDS = ("kind", "status")
EVIDENCE_RUNS = 50


class GlossaryError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def normalized(text: Any) -> str:
    return " ".join(re.findall(r"\w+", str(text or "").casefold()))


def _words(raw: Any, path: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_WORDS or any(
            not isinstance(word, str) or not normalized(word) or len(word) > MAX_TERM for word in raw):
        raise GlossaryError("glossary_invalid", f"{path}: up to {MAX_WORDS} words of up to {MAX_TERM} characters.")
    return list(dict.fromkeys(word.strip() for word in raw))


def _maps_to(raw: Any, path: str) -> dict[str, str] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {"source", "field", "value"} or raw["field"] not in MAPPABLE_FIELDS \
            or any(not isinstance(raw[key], str) or not raw[key].strip() or len(raw[key]) > MAX_TERM for key in raw):
        fields = ", ".join(MAPPABLE_FIELDS)
        raise GlossaryError("glossary_invalid", f"{path}: maps_to names a source, a field ({fields}) and a value.")
    return {key: raw[key].strip() for key in ("source", "field", "value")}


def _text(item: dict[str, Any], key: str, path: str) -> str:
    value = item.get(key)
    if value is not None and not isinstance(value, str):
        raise GlossaryError("glossary_invalid", f"{path}: {key} is text.")
    return (value or "").strip()


def validated(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) > MAX_ENTRIES:
        raise GlossaryError("glossary_invalid", f"The glossary is a list of up to {MAX_ENTRIES} terms.")
    entries, seen = [], set()
    for index, item in enumerate(raw):
        path = f"entries[{index}]"
        if not isinstance(item, dict) or set(item) - {"term", "definition", "synonyms", "avoid", "maps_to"}:
            raise GlossaryError("glossary_invalid", f"{path}: term, definition, synonyms, avoid and maps_to only.")
        term = _text(item, "term", path)
        if not normalized(term) or len(term) > MAX_TERM:
            raise GlossaryError("glossary_invalid", f"{path}: a term of up to {MAX_TERM} characters.")
        if normalized(term) in seen:
            raise GlossaryError("glossary_duplicate", f"{path}: '{term}' is listed twice.")
        seen.add(normalized(term))
        definition = _text(item, "definition", path)
        if len(definition) > MAX_DEFINITION:
            raise GlossaryError("glossary_invalid", f"{path}: a definition of up to {MAX_DEFINITION} characters.")
        entries.append({"term": term, "definition": definition, "synonyms": _words(item.get("synonyms"), path),
                        "avoid": _words(item.get("avoid"), path), "maps_to": _maps_to(item.get("maps_to"), path)})
    return entries


def entries_of(project: Project | None) -> list[dict[str, Any]]:
    stored = dict(dict(getattr(project, "config", None) or {}).get(GLOSSARY_KEY) or {})
    return [dict(entry) for entry in stored.get("entries") or [] if isinstance(entry, dict)]


async def _seen_values(db: AsyncSession, workspace_id: str) -> dict[tuple[str, str], set[str]]:
    from ..workflow_runs.sources.gather import gathered_view

    runs = (await db.execute(select(WorkflowRun).where(WorkflowRun.project_id == workspace_id)
                             .order_by(WorkflowRun.created_at.desc()).limit(EVIDENCE_RUNS))).scalars().all()
    seen: dict[tuple[str, str], set[str]] = {}
    for run in runs:
        for entry in gathered_view(run).values():
            for item in entry.get("items") or []:
                for field in MAPPABLE_FIELDS:
                    if item.get(field):
                        seen.setdefault((str(entry.get("source")), field), set()).add(normalized(item[field]))
    return seen


def _require_bound_sources(project: Project, entries: list[dict[str, Any]]) -> None:
    from ..workflow_runs.sources.binding import bound_keys

    bound = bound_keys(project)
    for entry in entries:
        target = entry["maps_to"]
        if target is not None and target["source"] not in bound:
            raise GlossaryError("glossary_unknown_source",
                                f"'{entry['term']}': no source named '{target['source']}' is connected here.")


async def checked_entries(db: AsyncSession, project: Project | None) -> list[dict[str, Any]]:
    # Checked whenever it is read: a run that gathers the value since makes a mapping usable, an unbound source not.
    from ..workflow_runs.sources.binding import bound_keys

    entries = entries_of(project)
    if project is None or not any(entry.get("maps_to") for entry in entries):
        return entries
    bound, seen = bound_keys(project), await _seen_values(db, project.id)
    for entry in entries:
        target = entry.get("maps_to")
        if target:
            found = normalized(target["value"]) in seen.get((target["source"], target["field"]), set())
            entry["maps_to"] = {**{key: target[key] for key in ("source", "field", "value")},
                                "verified": target["source"] in bound and found}
    return entries


async def save_glossary(db: AsyncSession, *, project: Project, raw: Any, actor_id: str) -> dict[str, Any]:
    before = {normalized(entry.get("term")) for entry in entries_of(project)}
    entries = validated(raw)
    _require_bound_sources(project, entries)
    after = {normalized(entry["term"]) for entry in entries}
    project.config = {**dict(project.config or {}),
                      GLOSSARY_KEY: {"entries": entries, "updated_at": utc_now().isoformat(), "updated_by": actor_id}}
    db.add(AuditLog(user_id=actor_id, action=AUDIT_ACTION, resource_type="workspace", resource_id=project.id,
                    project_id=project.id, details={"terms": len(entries), "added": len(after - before),
                                                    "removed": len(before - after)}))
    await db.flush()
    return await glossary_view(db, project)


async def glossary_view(db: AsyncSession, project: Project) -> dict[str, Any]:
    stored = dict(dict(project.config or {}).get(GLOSSARY_KEY) or {})
    return {"workspace_id": project.id, "entries": await checked_entries(db, project),
            "updated_at": stored.get("updated_at")}


def lookup(entries: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    padded = f" {normalized(text)} "
    return [entry for entry in entries
            if any(f" {normalized(word)} " in padded for word in [entry.get("term"), *(entry.get("synonyms") or [])]
                   if normalized(word))]


def usable_mapping(entry: dict[str, Any]) -> dict[str, str] | None:
    target = entry.get("maps_to")
    return {key: target[key] for key in ("source", "field", "value")} if target and target.get("verified") else None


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


__all__ = ["AUDIT_ACTION", "GLOSSARY_KEY", "GlossaryError", "checked_entries", "entries_of", "glossary_view", "lookup",
           "normalized", "run_glossary", "save_glossary", "snapshot_glossary", "usable_mapping", "validated"]
