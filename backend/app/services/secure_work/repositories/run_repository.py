"""A repository for runs, added through a connection."""

from __future__ import annotations

import re
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AuditLog, CodeRepository, ConnectorNamedConnection, User
from ...named_connections.contract import DEFAULT_CONNECTION_NAME
from ...workflow_run_contracts.workspace_environment import APP_ENVIRONMENT_FILE, RECORD_APPS_KEY, reported_apps
from ..intake.connections import connection_config_of, workspace_connections
from .hosts import RepositoryHost, repository_connectors, repository_host
from .record import save_setup

RIGHTS = ("read", "branch", "write", "pr")
_REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}(/[A-Za-z0-9._-]{1,100}){1,2}$")
_BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")


def _refused(code: str, message: str, status: int = 422) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def _repository(raw: Any) -> str:
    text = str(raw or "").strip().strip("/").removesuffix(".git")
    if not _REPOSITORY.match(text) or ".." in text:
        raise _refused("repository_invalid", "The repository is owner/name, e.g. demo-org/demo-shop.")
    return text


def _branch(raw: Any) -> str:
    text = str(raw or "").strip() or "main"
    if not _BRANCH.match(text) or ".." in text or text.startswith(("-", "/")):
        raise _refused("branch_invalid", "The base branch is a branch name, e.g. main.")
    return text


def _connectors() -> list[str]:
    return sorted(repository_connectors(), key=lambda key: _host(key).position)


def _host(connector: str) -> RepositoryHost:
    host = repository_host(connector)
    if host is None:
        raise _refused("repository_provider_not_installed", "This repository's provider is not installed.", 409)
    return host


def _choose_connection() -> str:
    labels = [_host(connector).label for connector in _connectors()]
    if not labels:
        return "No repository provider is installed on this platform."
    named = " or ".join(part for part in (", ".join(labels[:-1]), labels[-1]) if part)
    return f"Choose one of this Workspace's {named} connections."


async def connections(db: AsyncSession, workspace_id: str) -> list[dict[str, Any]]:
    listed = []
    for connector in _connectors():
        for row in await workspace_connections(db, workspace_id, connector):
            entry = {"id": row["id"], "name": row["name"], "connector": connector,
                     "bound_scopes": row.get("bound_scopes") or []}
            # The Workspace's default entry of a connector that is a default connection: list it by
            # that connection's own id and name, never as "default".
            alias = next(iter(row.get("aliases") or []), None)
            named = await db.get(ConnectorNamedConnection, alias) if alias else None
            if named is not None:
                if any(other["id"] == named.id for other in listed):
                    continue
                entry.update(id=named.id, name=named.name, bound_scopes=sorted(named.bound_scopes or []))
            elif row.get("default"):
                entry["name"] = f"{connector.capitalize()} (default connection)"
            if not any(other["id"] == entry["id"] for other in listed):
                listed.append(entry)
    return listed


async def _connection(db: AsyncSession, workspace_id: str,
                      connection_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    entry = next((row for row in await connections(db, workspace_id) if row["id"] == connection_id), None)
    if entry is None:
        raise _refused("connection_not_found", _choose_connection())
    config = await connection_config_of(db, workspace_id, entry["connector"], connection_id)
    if config is None:
        raise _refused("connection_not_found", "That connection is gone; choose another.")
    return entry, config


def clone_url(connector: str, config: dict[str, Any], repository: str) -> str:
    return _host(connector).clone_url(config, repository)


async def detect(db: AsyncSession, workspace_id: str, body: dict[str, Any]) -> dict[str, Any]:
    entry, config = await _connection(db, workspace_id, str(body.get("connection_id") or ""))
    repository, branch = _repository(body.get("repository")), _branch(body.get("base_branch"))
    list_files = _host(entry["connector"]).list_files
    if list_files is None:
        return {"repository": repository, "base_branch": branch, "exists": None, "apps": [],
                "apps_found_at": "first_run"}
    try:
        paths = await list_files(config, repository, branch)
    except httpx.HTTPError as error:
        raise _refused("repository_unreadable", f"The connection could not be reached: {type(error).__name__}.",
                       409) from None
    if paths is None:
        return {"repository": repository, "base_branch": branch, "exists": False, "apps": [], "apps_found_at": "now"}
    files = [path for path in paths if path == APP_ENVIRONMENT_FILE or path.endswith(f"/{APP_ENVIRONMENT_FILE}")]
    return {"repository": repository, "base_branch": branch, "exists": True,
            "apps": reported_apps({RECORD_APPS_KEY: files}), "apps_found_at": "now"}


def _rights(raw: Any) -> dict[str, bool]:
    chosen = raw if isinstance(raw, dict) else {}
    return {right: bool(chosen.get(right, True)) for right in RIGHTS}


async def add(db: AsyncSession, *, user: User, workspace_id: str, body: dict[str, Any]) -> CodeRepository:
    from ...code_intelligence.repository import create_code_repository

    entry, config = await _connection(db, workspace_id, str(body.get("connection_id") or ""))
    repository, branch = _repository(body.get("repository")), _branch(body.get("base_branch"))
    existing = (await db.execute(select(CodeRepository.id).where(
        CodeRepository.project_id == workspace_id, CodeRepository.name == repository))).first()
    if existing is not None:
        raise _refused("repository_exists", f"{repository} is already a repository of this Workspace.", 409)
    url = clone_url(entry["connector"], config, repository)
    apps = reported_apps({RECORD_APPS_KEY: [str(app.get("environment_file") or "") for app in body.get("apps") or []
                                            if isinstance(app, dict)]})
    created = await create_code_repository(db, {
        "project_id": workspace_id, "name": repository, "provider": entry["connector"], "default_branch": branch,
        "remote_url": url, "repo_root": url, "is_active": True,
        "description": str(body.get("description") or "").strip()[:500],
        "config_json": {"operation_policy": {**_rights(body.get("rights")), "index": False},
                        "created_from": "run_repository", "connection_id": entry["id"],
                        **({RECORD_APPS_KEY: apps} if apps else {})}})
    repo = await db.get(CodeRepository, created["id"])
    if entry["bound_scopes"] and entry["id"] != DEFAULT_CONNECTION_NAME:
        row = await db.get(ConnectorNamedConnection, entry["id"])
        if row is not None and repository.lower() not in {scope.lower() for scope in row.bound_scopes or []}:
            row.bound_scopes = sorted({*(row.bound_scopes or []), repository.lower()})
    test = str(body.get("test_command") or "").strip()
    if test:
        await save_setup(db, user=user, repo=repo, payload={"test_commands": [test], "pr_target_branch": branch})
    db.add(AuditLog(user_id=user.id, action="code_repository.run_repository_added", resource_type="code_repository",
                    project_id=repo.project_id,
                    resource_id=repo.id, details={"workspace_id": workspace_id, "repository": repository,
                                                  "connection_id": entry["id"], "rights": _rights(body.get("rights")),
                                                  "apps": len(apps), "test_command": bool(test)}))
    await db.commit()
    await db.refresh(repo)
    return repo


__all__ = ["RIGHTS", "add", "clone_url", "connections", "detect"]
