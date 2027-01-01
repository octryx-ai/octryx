"""How a repository is named on its provider: a Workspace record's path and the ``<provider>:<path>`` reference."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

PROVIDERS = ("github", "gitlab", "bitbucket")
SNAPSHOT_PROVIDER = "knowledge_snapshot"
_SERVER_NAME = re.compile(r"(?:^|/)projects/([^/]+)/repos/([^/]+)$")


@dataclass(frozen=True, slots=True)
class RepoRef:
    provider: str
    path: str

    def args(self) -> dict[str, Any]:
        if self.provider == "github":
            return {"repository": self.path}
        if self.provider == "gitlab":
            return {"project": self.path}
        project_key, _, slug = self.path.partition("/")
        return {"project_key": project_key, "repo_slug": slug}

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


def parse_repository(value: str | None) -> RepoRef | None:
    provider, _, path = str(value or "").strip().partition(":")
    provider, path = provider.lower(), path.strip().strip("/")
    if provider not in PROVIDERS or path.count("/") < 1:
        return None
    return RepoRef(provider, path)


def record_path(name: str | None) -> str:
    # Bitbucket Server record names differ from the run's <owner>/<repo>; without this the coding setup is never found.
    text = str(name or "").strip().strip("/").lower()
    match = _SERVER_NAME.search(text)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    head, _, rest = text.partition("/")
    return rest if head in PROVIDERS and rest.count("/") >= 1 else text


def central_source_id(config: Any) -> str:
    # The registered source a snapshot record was made from.
    return str(dict(dict(config or {}).get("central_source") or {}).get("connector_id") or "").strip()


def _provider_of(source_scope: Any, source_key: str | None) -> str | None:
    scope = source_scope if isinstance(source_scope, dict) else {}
    remote = urlparse(str(scope.get("remote") or "").strip().lower())
    for provider in PROVIDERS:
        if provider in remote.netloc or f"/{provider}/" in f"{remote.path}/":
            return provider
    prefix = str(source_key or "").strip().lower().split("-", 1)[0]
    return prefix if prefix in PROVIDERS else None


def run_reference(name: str | None, provider: str | None, *, source_scope: Any = None,
                  source_key: str | None = None) -> str | None:
    # A snapshot record has no provider of its own: its registered source names it.
    provider = provider if provider in PROVIDERS else _provider_of(source_scope, source_key)
    ref = f"{provider}:{record_path(name)}" if provider else ""
    return ref if parse_repository(ref) is not None else None


__all__ = [
    "PROVIDERS",
    "SNAPSHOT_PROVIDER",
    "RepoRef",
    "central_source_id",
    "parse_repository",
    "record_path",
    "run_reference",
]
