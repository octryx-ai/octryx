"""A Workspace's named-entity languages: which installed models the person and place detectors run with."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, WorkspaceContentNer
from ...time_utils import utc_now
from ..content_detection.ner import installed_languages
from ..content_detection.vocabulary import NER_DETECTOR_IDS
from ..content_handling.plan import ACTION_NONE, AUDIT_ACTION, AUDIT_RESOURCE
from ..content_handling.store import ner_languages, parse_languages, workspace_settings

NER_LANGUAGES = "ner_languages"
CODE_LANGUAGE_UNAVAILABLE = "content_handling_ner_language_unavailable"
CODE_LANGUAGES_REQUIRED = "content_handling_ner_languages_required"
CODE_LANGUAGES_IN_USE = "content_handling_ner_languages_in_use"


async def ner_view(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    return {"installed": list(installed_languages()), "languages": list(await ner_languages(db, workspace_id))}


async def require_languages(db: AsyncSession, workspace_id: str, kind: str, action: str | None) -> None:
    if kind not in NER_DETECTOR_IDS or action in (None, ACTION_NONE):
        return
    if not await ner_languages(db, workspace_id):
        raise HTTPException(status_code=422, detail={
            "code": CODE_LANGUAGES_REQUIRED,
            "message": "Choose the languages for named-entity recognition before this kind acts."})


def _chosen(body: Any) -> tuple[str, ...]:
    raw = body.get("languages") if isinstance(body, dict) else None
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise HTTPException(status_code=422, detail={
            "code": CODE_LANGUAGE_UNAVAILABLE, "message": "The body lists the languages, for example [\"de\"]."})
    missing = sorted(set(raw) - set(installed_languages()))
    if missing:
        raise HTTPException(status_code=422, detail={
            "code": CODE_LANGUAGE_UNAVAILABLE, "languages": missing,
            "message": "These languages have no installed named-entity model on this instance."})
    return parse_languages(",".join(raw))


async def set_ner_languages(db: AsyncSession, workspace_id: str, body: Any, *, user_id: str) -> dict[str, Any]:
    chosen = _chosen(body)
    acting = sorted(kind for kind, action in (await workspace_settings(db, workspace_id)).items()
                    if kind in NER_DETECTOR_IDS and action != ACTION_NONE)
    if not chosen and acting:
        raise HTTPException(status_code=409, detail={
            "code": CODE_LANGUAGES_IN_USE, "kinds": acting,
            "message": "Named-entity kinds still act; set them to the default first."})
    row = (await db.execute(select(WorkspaceContentNer).where(WorkspaceContentNer.workspace_id == workspace_id)
                            .with_for_update())).scalar_one_or_none()
    old = row.languages if row is not None else ""
    new = ",".join(chosen)
    if old != new:
        table = WorkspaceContentNer
        unchanged = (table.workspace_id == workspace_id, table.languages == old)
        if row is None:
            db.add(table(workspace_id=workspace_id, languages=new, updated_by=user_id, updated_at=utc_now()))
        elif not new:
            await db.execute(delete(table).where(*unchanged))
        else:
            await db.execute(update(table).where(*unchanged).values(languages=new, updated_by=user_id,
                                                                    updated_at=utc_now()))
        db.add(AuditLog(user_id=user_id, action=AUDIT_ACTION, resource_type=AUDIT_RESOURCE,
                        resource_id=f"{workspace_id}:{NER_LANGUAGES}", project_id=workspace_id,
                        details={"workspace_id": workspace_id, "kind": NER_LANGUAGES, "old": old or None,
                                 "new": new or None}))
        await db.flush()
    return {"workspace_id": workspace_id, "languages": list(chosen)}


__all__ = ["CODE_LANGUAGES_IN_USE", "CODE_LANGUAGES_REQUIRED", "CODE_LANGUAGE_UNAVAILABLE", "ner_view",
           "require_languages", "set_ner_languages"]
