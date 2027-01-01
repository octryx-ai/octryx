"""History leads, stated decisions and suggested checks for one changed file.

Everything returned here is a lead for a reviewer and never a result of the dependency graph. A commit other than
the indexed revision is marked as earlier, because the file may have held different text at that commit.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import PurePosixPath
from typing import Any

from .formats import CODE_SUFFIXES
from .git_objects import COMMIT_ID
from .history import MAX_REFERENCES, issue_references
from .sql_ddl import Index, read_ddl
from .ticket_references import TOKEN_SHAPE

__all__ = ["MAX_FILE_COMMITS", "history_insights", "needs_text", "safe_subject", "suggested_checks"]

MAX_FILE_COMMITS = 5
MAX_SUBJECT_CHARS = 200

_CONFIGURATION = frozenset(".yaml .yml .ini .cfg .cnf .conf .properties .toml .config .json .jsonc .env".split())
_YAML = frozenset((".yaml", ".yml"))
_SCRIPTS = frozenset(".sh .bash .zsh .ksh .ps1 .psm1 .bat .cmd".split())
_LOCK_FILES = frozenset(("package-lock.json", "npm-shrinkwrap.json"))
_MIGRATION_FOLDERS = frozenset(("migration", "migrations", "alembic"))
_VERSIONED_SQL = re.compile(r"(?:[VU][0-9][\w.]*|R)__.+\.sql", re.IGNORECASE)
_YAML_PIN = re.compile(
    r"^[ \t]*(?:-[ \t]+)?(?:image|tag|newTag|digest|targetRevision|appVersion)[ \t]*:[ \t]*[^\s#]", re.MULTILINE
)
_BASE_IMAGE = re.compile(r"^[ \t]*FROM[ \t]+\S", re.MULTILINE | re.IGNORECASE)

# A subject with anything like a credential or an address is withheld as a whole, so no part of it can leak.
_PRIVATE = re.compile(
    r"://[^/\s@]+@"
    r"|[\w.+-]+@[\w-]+\.\w"
    r"|-----BEGIN"
    r"|(?:password|passwd|passphrase|pwd|secret|token|api[ _-]?key|access[ _-]?key|private[ _-]?key|credential)"
    r"s?[\"']?\s*(?:[:=]|(?:is|was|to)\b)\s*\S"
    r"|\b(?:bearer|basic)\s+[a-z0-9._~+/=-]{16,}"
    rf"|{TOKEN_SHAPE}",
    re.IGNORECASE,
)
# Only wording that states a reason or a rejected alternative. A subject without it has no known rationale.
_RATIONALE = re.compile(
    r"\b(?:because|due to|so that|in order to|to avoid|to prevent|instead of|rather than|decided to)\s+\S"
    r"|\b(?:decision|reason|rationale):\s*\S",
    re.IGNORECASE,
)


def safe_subject(message: object, *, refuse: Callable[[str], bool] | None = None) -> str | None:
    """Return the first line of a commit message, or None when it is missing or may hold private data."""
    subject = _first_line(message)
    if not subject or not subject.isprintable() or _PRIVATE.search(subject) or (refuse and refuse(subject)):
        return None
    return subject if len(subject) <= MAX_SUBJECT_CHARS else subject[: MAX_SUBJECT_CHARS - 1].rstrip() + "…"


def history_insights(
    location: tuple[str, str, str],
    commits: Iterable[Mapping[str, Any]],
    *,
    refuse: Callable[[str], bool] | None = None,
) -> list[dict[str, Any]]:
    """Describe the commits of the file at ``location``, a repository, a revision and a path.

    A commit gives one history row per distinct issue reference, or a single row without ``ticket`` when it has none.
    A decision is reported only when the supplied subject states one, and always repeats that subject unchanged.
    It is reported once per commit, with the first reference.
    ``refuse`` lets a host withhold more subjects than the built-in rules do.
    """
    revision = location[1]
    rows: list[dict[str, Any]] = []
    seen = set()
    for item in commits:
        commit = item.get("commit")
        if not isinstance(commit, str) or not COMMIT_ID.fullmatch(commit) or commit in seen:
            continue
        if len(seen) == MAX_FILE_COMMITS:
            break
        seen.add(commit)
        current = commit == revision
        subject = safe_subject(item.get("subject"), refuse=refuse)
        stated = {"subject": subject} if subject else {}
        details = [{"commit": commit, "ticket": ticket, **stated} for ticket in _tickets(item)]
        details = details or [{"commit": commit, **stated}]
        code = "change_at_revision" if current else "earlier_change"
        rows.extend(_insight("history", location, code, **detail) for detail in details)
        if subject and _RATIONALE.search(subject):
            code = "rationale_at_revision" if current else "earlier_rationale"
            rows.append(_insight("decision", location, code, **details[0]))
    return rows


def needs_text(path: str) -> bool:
    """Whether the text of the file can add checks to those its path already suggests."""
    file = PurePosixPath(path)
    return file.suffix.lower() in _YAML | {".sql"} or _is_dockerfile(file.name)


def suggested_checks(
    location: tuple[str, str, str], text: str | None = None, *, pinned: bool = False
) -> list[dict[str, Any]]:
    """Suggest what to verify for a changed file, whether or not a test for it is known.

    ``text`` must be the text at the revision of ``location``. Without it only the path is used.
    ``pinned`` says that the file is known to name a revision of another repository.
    """
    file = PurePosixPath(location[2])
    name, suffix = file.name, file.suffix.lower()
    found: dict[str, int | None] = {}
    declarations = list(read_ddl(text)) if text and suffix == ".sql" else []
    indexes = sum(1 if isinstance(item, Index) else len(item.indexes) for item in declarations)
    if indexes:
        found["sql_index"] = indexes
    if declarations or _is_migration(file):
        found["sql_migration"] = None
    if pinned or _has_pin(name, suffix, text or ""):
        found["deployment_pin"] = None
    if (suffix in _CONFIGURATION and name not in _LOCK_FILES) or name == ".env" or name.startswith(".env."):
        found["configuration"] = None
    if suffix in CODE_SUFFIXES | _SCRIPTS | {".sql"}:
        found["regression"] = None
    return [
        _insight("check", location, code, **({} if count is None else {"count": count}))
        for code, count in found.items()
    ]


def _is_migration(file: PurePosixPath) -> bool:
    if file.suffix.lower() not in (".sql", ".py") or file.name == "__init__.py":
        return False
    folders = {part.lower() for part in file.parts[:-1]}
    return bool(folders & _MIGRATION_FOLDERS or _VERSIONED_SQL.fullmatch(file.name))


def _is_dockerfile(name: str) -> bool:
    return name.lower().startswith("dockerfile") or name.lower().endswith(".dockerfile")


def _has_pin(name: str, suffix: str, text: str) -> bool:
    if _is_dockerfile(name):
        return bool(_BASE_IMAGE.search(text))
    return suffix in _YAML and bool(_YAML_PIN.search(text))


def _first_line(message: object) -> str:
    lines = message.strip().splitlines() if isinstance(message, str) else []
    return " ".join(lines[0].split()) if lines else ""


def _tickets(item: Mapping[str, Any]) -> list[str]:
    """Return the distinct references of a commit. Bare numbers come last, because they say the least."""
    recorded = item.get("references")
    known = [value for value in recorded if isinstance(value, str)] if isinstance(recorded, (list, tuple)) else []
    # The references are read again, so that only text in the form of an issue reference can pass.
    found = dict.fromkeys([*issue_references(_first_line(item.get("subject"))), *issue_references(" ".join(known))])
    return sorted(found, key=lambda reference: reference.startswith("#"))[:MAX_REFERENCES]


def _insight(kind: str, location: tuple[str, str, str], code: str, **details: Any) -> dict[str, Any]:
    repository, revision, path = location
    return {"kind": kind, "repository": repository, "path": path, "revision": revision, "code": code, **details}
