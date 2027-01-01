"""The repository of a chat's phased start: on the card before Allow, and the run gets it like the Work item dialog."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import CodeRepository
from ...models.project.knowledge_source_sync import KnowledgeSourceConnector
from ..repository_identity import central_source_id, record_path, run_reference

_REPOSITORY_STEPS = ("scm.", "workspace.prepare", "pipeline.run")


def _text(value: Any) -> str:
    return str(value or "").strip()


def needs_repository(definition: dict[str, Any]) -> bool:
    configs = [dict(node.get("config") or {}) for node in definition.get("nodes") or [] if isinstance(node, dict)]
    return any(_text(config.get("action") or config.get("tool")).startswith(_REPOSITORY_STEPS) for config in configs)


async def repository_options(db: AsyncSession, project_id: str | None) -> list[dict[str, Any]]:
    if not project_id:
        return []
    repos = list((await db.execute(select(CodeRepository).where(
        CodeRepository.project_id == project_id, CodeRepository.is_active.is_(True)).order_by(CodeRepository.name)
    )).scalars())
    ids = {central_source_id(repo.config_json) for repo in repos}
    sources = {row.id: row for row in (await db.execute(select(KnowledgeSourceConnector).where(
        KnowledgeSourceConnector.id.in_(ids - {""})))).scalars()} if ids - {""} else {}
    options = []
    for repo in repos:
        source = sources.get(central_source_id(repo.config_json))
        ref = run_reference(repo.name, repo.provider, source_scope=source.scope if source else None,
                            source_key=source.connector_key if source else None)
        if ref:
            options.append({"id": repo.id, "name": repo.name, "path": record_path(repo.name), "ref": ref,
                            "coding": bool(dict(repo.config_json or {}).get("coding_setup"))})
    return options


def named_in(message: str, options: list[dict[str, Any]]) -> dict[str, Any] | None:
    text = (message or "").lower()
    by_path = [option for option in options if re.search(rf"(?<![\w/-]){re.escape(option['path'])}(?![\w/-])", text)]
    if len(by_path) == 1:
        return by_path[0]
    by_slug = [option for option in options
               if re.search(rf"(?<![\w/-]){re.escape(option['path'].rsplit('/', 1)[-1])}(?![\w/-])", text)]
    return by_slug[0] if len(by_slug) == 1 else None


def _chosen(option: dict[str, Any], source: str) -> dict[str, Any]:
    return {"ref": option["ref"], "name": option["name"], "id": option["id"], "source": source}


async def repository_choice(db: AsyncSession, *, project_id: str | None, message: str, definition: dict[str, Any],
                            item_id: str | None) -> dict[str, Any] | None:
    from ..workflow_runs.definition_of_ready import default_repository

    if not needs_repository(definition):
        return None
    options = await repository_options(db, project_id)
    listed = [{key: option[key] for key in ("id", "name", "ref")} for option in options]
    named = named_in(message, options)
    coding = [option for option in options if option["coding"]]
    if named is not None:
        chosen = _chosen(named, "request")
    elif len(coding) == 1:
        chosen = _chosen(coding[0], "only_coding_repository")
    else:
        ready = await default_repository(db, item_id, project_id)
        chosen = {"ref": ready, "name": ready, "id": None, "source": "work_item"} if ready else {
            "ref": None, "name": None, "id": None, "source": None}
    return {**chosen, "required": True, "options": listed}


def choose(repository: dict[str, Any], value: str) -> dict[str, Any] | None:
    option = next((option for option in repository.get("options") or []
                   if _text(value) in (option["id"], option["ref"])), None)
    return {**repository, **_chosen(option, "chosen")} if option is not None else None


def missing_text(repository: dict[str, Any] | None) -> str | None:
    if repository is None or repository.get("ref"):
        return None
    names = ", ".join(option["name"] for option in repository.get("options") or [])
    return ("Choose the repository the run works in" + (f" ({names})" if names else
                                                        ": this Workspace has no repository a run can use yet") + ".")


__all__ = ["choose", "missing_text", "named_in", "needs_repository", "repository_choice", "repository_options"]
