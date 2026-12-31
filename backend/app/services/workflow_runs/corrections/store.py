"""Where corrections are kept (``correction_signatures``) and the Workspace's settings for them."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ....models import CorrectionSignature, Project
from ....time_utils import utc_now
from ...check_proposal_store.signatures import WORKSPACE_WIDE, get_signature, view
from . import signature

CONFIG_KEY = "check_proposals"
SETTING_KEYS = ("threshold", "approver_permission", "sources")
RUN_LINK = "/chat?area=work&work_view=runs&run_id={run_id}"
SESSION_LINK = "/chat?session_id={session_id}"
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Correction:
    """One correction as its source saw it; ``people`` are names to redact besides the Workspace's members."""

    source: str
    check_kind: str
    message: str
    file: str = ""
    run_id: str = ""
    work_item_key: str = ""
    link: str = ""
    people: tuple[Any, ...] = field(default=())
    #: The code state for a check proposal's proof, as far as the source knows it: ``before_sha`` / ``after_sha``
    #: (commits) or ``before_tree`` / ``after_tree`` (git tree ids of the run's working copy), and ``paths``.
    code: dict[str, Any] = field(default_factory=dict)
    ref: str = ""  # the source's own id (a comment's), so one occurrence seen twice (webhook and poll) counts once
    #: Platform user ids of the people who made the correction: four eyes never lets them approve its proposal alone.
    by: tuple[str, ...] = field(default=())
    #: Keyed on its own (redacted) words rather than their normalised shape: a written lesson is never merged into
    #: another that only differs inside quotes or code.
    exact: bool = False


def settings(project: Project | None) -> dict[str, dict[str, Any]]:
    """The three settings with their source (``default`` or ``workspace``), as the contract's ``GET /settings``."""
    defaults = signature.data()["settings"]
    stored = dict(dict(getattr(project, "config", None) or {}).get(CONFIG_KEY) or {})
    view: dict[str, dict[str, Any]] = {}
    for name in SETTING_KEYS:
        value = stored.get(name)
        valid = (isinstance(value, int) and not isinstance(value, bool) and value >= 1) if name == "threshold" else (
            isinstance(value, list) and all(item in defaults["sources"] for item in value)) if name == "sources" else (
            isinstance(value, str) and bool(value.strip()))
        view[name] = {"value": value if valid else defaults[name], "source": "workspace" if valid else "default"}
    return view


async def _names(db: Any, project_id: str, people: tuple[Any, ...]) -> tuple[str, ...]:
    from ..work_roles import workspace_humans

    members = await workspace_humans(db, project_id)
    return signature.name_parts([*members.values(), *people])


async def capture(db: Any, project_id: str | None, repository: str | None, app: str, correction: Correction,
                  ) -> CorrectionSignature | None:
    """Keep ``correction`` for the Workspace, repository and app; the signature row, or ``None`` when the source is
    off, the correction says nothing, or keeping it failed (logged, never raised)."""
    if not project_id or not repository or not str(correction.message or "").strip():
        return None
    try:
        async with db.begin_nested():
            return await _capture(db, project_id, repository, app or ".", correction)
    except Exception:  # noqa: BLE001 - a correction is information, never in the way of what caused it
        _LOG.warning("correction_capture_failed", extra={"source": correction.source}, exc_info=True)
        return None


async def _capture(db: Any, project_id: str, repository: str, app: str,
                   correction: Correction) -> CorrectionSignature | None:
    from ....metrics.correction_metrics import CAPTURED, OVER_THRESHOLD
    from ....metrics.hook import on_commit

    project = await db.get(Project, project_id)
    current = settings(project)
    if correction.source not in current["sources"]["value"]:
        return None
    names = await _names(db, project_id, correction.people)
    message = signature.normalise(signature.redact(correction.message, names))
    if not re.sub(r"<\w+>", "", message).strip(" .,:;-()[]"):
        return None  # nothing but placeholders: says nothing about what was wrong
    pattern = signature.file_pattern(correction.file)
    words = " ".join(signature.redact(correction.message, names).split()) if correction.exact else message
    key = signature.key(correction.check_kind, pattern, words)
    now = utc_now()
    row = await _row(db, project_id, repository, app, key)
    if row is not None and correction.ref and any(item.get("ref") == correction.ref for item in row.occurrences or []):
        return row
    if row is None:
        hint = signature.kind_hint(correction.check_kind)
        row = CorrectionSignature(project_id=project_id, repository=repository, app=app, signature_key=key,
                                  check_kind=correction.check_kind, kind_hint=hint,
                                  file_pattern=pattern, message=message, repeats=0, first_seen=now, last_seen=now,
                                  occurrences=[])
        try:
            async with db.begin_nested():
                db.add(row)
                await db.flush()
        except IntegrityError:  # a concurrent capture created it first: count on that row
            row = await _row(db, project_id, repository, app, key)
            if row is None:
                return None
    occurrence = {"source": correction.source, "run_id": correction.run_id or None,
                  "work_item_key": correction.work_item_key or None, "at": now.isoformat(),
                  "excerpt": signature.excerpt(correction.message, names),
                  "link": correction.link or (RUN_LINK.format(run_id=correction.run_id) if correction.run_id else None),
                  **{name: value for name, value in correction.code.items() if value},
                  **({"ref": correction.ref} if correction.ref else {}),
                  **({"by": sorted({str(item) for item in correction.by if item})} if correction.by else {})}
    limit = int(signature.data()["max_occurrences"])
    row.occurrences = [occurrence, *list(row.occurrences or [])][:limit]
    row.repeats = int(row.repeats or 0) + 1
    row.last_seen = now
    crossed = row.over_threshold_at is None and row.repeats >= int(current["threshold"]["value"])
    if crossed:
        row.over_threshold_at = now
    await db.flush()
    source, hint = correction.source, row.kind_hint
    on_commit(db, lambda: CAPTURED.inc(source=source))
    if crossed:
        on_commit(db, lambda: OVER_THRESHOLD.inc(kind_hint=hint))
    await _updated(db, row.id)
    return row


async def _updated(db: Any, signature_id: str) -> None:
    from ...check_proposal_store import signature_updated

    try:
        async with db.begin_nested():
            await signature_updated(db, signature_id)
    except Exception:  # noqa: BLE001 - a failed proposal never drops the correction
        _LOG.warning("check_proposal_update_failed", extra={"signature_id": signature_id}, exc_info=True)


async def _row(db: Any, project_id: str, repository: str, app: str, key: str) -> CorrectionSignature | None:
    return (await db.execute(select(CorrectionSignature).where(
        CorrectionSignature.project_id == project_id, CorrectionSignature.repository == repository,
        CorrectionSignature.app == app, CorrectionSignature.signature_key == key,
    ).with_for_update())).scalar_one_or_none()


__all__ = ["CONFIG_KEY", "SESSION_LINK", "WORKSPACE_WIDE", "Correction", "RUN_LINK", "capture", "get_signature",
           "settings", "view"]
