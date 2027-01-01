"""Editing a flow's blocks: the author or a Workspace admin saves a draft next to the version that runs, then
publishes it; a draft only of read-only steps publishes at once, any other is published by a second admin."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FlowDefinition, FlowDefinitionVersion, Project, Task, User
from ..flow_access.authoring import ADMIN_ROLES
from .blocks import block_specs, blocks_of, compile_blocks
from .views import flow_key, may_change, visible_flow


async def _found(db: AsyncSession, task: Task) -> FlowDefinition | None:
    return (await db.execute(select(FlowDefinition).where(
        FlowDefinition.key == flow_key(task), FlowDefinition.project_id == task.project_id))).scalar_one_or_none()


async def _definition(db: AsyncSession, task: Task) -> FlowDefinition:
    found = await _found(db, task)
    if found is None:
        raise HTTPException(status_code=409, detail={"code": "flow_definition_missing",
                                                     "message": "This flow has no workflow to edit."})
    return found


async def _draft(db: AsyncSession, definition: FlowDefinition) -> FlowDefinitionVersion | None:
    return (await db.execute(select(FlowDefinitionVersion).where(
        FlowDefinitionVersion.flow_id == definition.id, FlowDefinitionVersion.status == "draft",
    ).order_by(FlowDefinitionVersion.version.desc()).limit(1))).scalar_one_or_none()


async def editor_view(db: AsyncSession, *, user: User, flow_id: str) -> dict[str, Any]:
    from ..workflow_runs.version_four_eyes import REVIEW_KEY

    task, role = await visible_flow(db, user, flow_id)
    definition = await _found(db, task)
    current = await db.get(FlowDefinitionVersion, definition.current_version_id) \
        if definition is not None and definition.current_version_id else None
    draft = await _draft(db, definition) if definition is not None else None
    review = dict(dict(draft.publish_metadata or {}).get(REVIEW_KEY) or {}) if draft is not None else {}
    published = blocks_of(current.definition_json if current is not None else None)
    drafted = blocks_of(draft.definition_json) if draft is not None else None
    return {"flow_id": task.id, "may_change": may_change(task, user, role),
            # None: changed outside this editor, which then neither shows it as blocks nor overwrites it.
            "blocks": published, "draft": drafted,
            "editable": drafted is not None if draft is not None else published is not None,
            "review": review.get("state"), "kinds": [spec.view() for spec in block_specs()]}


def _not_editable() -> HTTPException:
    return HTTPException(status_code=409, detail={
        "code": "flow_draft_not_editable",
        "message": "This flow was changed in Workflows; edit it there, so that change is not overwritten."})


async def require_editable(db: AsyncSession, task: Task) -> tuple[FlowDefinition, FlowDefinitionVersion | None]:
    # The draft, or without one the running version, must read as blocks: one changed elsewhere is not drafted over.
    definition = await _definition(db, task)
    draft = await _draft(db, definition)
    current = await db.get(FlowDefinitionVersion, definition.current_version_id) \
        if definition.current_version_id else None
    if blocks_of((draft or current).definition_json if (draft or current) is not None else None) is None:
        raise _not_editable()
    return definition, draft


async def save_draft(db: AsyncSession, *, user: User, flow_id: str, blocks: Any) -> dict[str, Any]:
    from ..flow_definitions import next_flow_version_number, validate_flow_definition
    from ..workflow_runs.version_four_eyes import REVIEW_KEY
    from .sources import require_bound_sources, require_when_for_built_in
    from .store import steward
    from .trigger_match import when_of

    task = await steward(db, user, flow_id)
    compiled = compile_blocks(blocks)
    report = validate_flow_definition(compiled)
    if not report["valid"]:
        raise HTTPException(status_code=422, detail={"code": "flow_blocks_invalid",
                                                     "message": report["errors"][0]["message"], "report": report})
    require_bound_sources(await db.get(Project, task.project_id), compiled)
    require_when_for_built_in(compiled, when_of(task))
    definition, draft = await require_editable(db, task)
    if draft is None:
        draft = FlowDefinitionVersion(
            flow_id=definition.id, version=await next_flow_version_number(db, flow_id=definition.id),
            status="draft", definition_json=compiled, validation_report=report, publish_metadata={},
            runtime_settings={}, policy_bindings={}, created_by=user.id)
        db.add(draft)
    elif blocks_of(draft.definition_json) != blocks_of(compiled):
        # A changed draft is a new proposal: an earlier review request no longer covers it, and it is now this
        # person's.
        draft.definition_json, draft.validation_report, draft.created_by = compiled, report, user.id
        draft.publish_metadata = {key: value for key, value in dict(draft.publish_metadata or {}).items()
                                  if key != REVIEW_KEY}
    await db.commit()
    return await editor_view(db, user=user, flow_id=flow_id)


async def publish_draft(db: AsyncSession, *, user: User, flow_id: str) -> dict[str, Any]:
    from ..flow_definitions import publish_flow_definition_version, request_review
    from ..workflow_runs.version_four_eyes import author_may_self_publish
    from .sources import require_when_for_built_in
    from .store import steward
    from .trigger_match import when_of

    task, role = await visible_flow(db, user, flow_id)
    await steward(db, user, flow_id)
    draft = await _draft(db, await _definition(db, task))
    if draft is None:
        raise HTTPException(status_code=409, detail={"code": "flow_draft_missing", "message": "There is no draft."})
    line = blocks_of(draft.definition_json)
    if line is None:
        raise _not_editable()
    compile_blocks(line)  # what a block's check refuses today is never published, though it opens in the editor
    require_when_for_built_in(draft.definition_json, when_of(task))  # the When may have gone since it was drafted
    if await author_may_self_publish(db, draft):
        await publish_flow_definition_version(db, version_id=draft.id, current_user=user, self_publish=True)
        state = "published"
    elif draft.created_by == user.id:
        # Never published by its author: a Workspace admin other than them publishes it after the review request.
        await request_review(db, version_id=draft.id, current_user=user)
        state = "awaiting_review"
    elif role in ADMIN_ROLES:
        # A Workspace admin other than the draft's author is its second person: publishing it is the four-eyes approval.
        await publish_flow_definition_version(db, version_id=draft.id, current_user=user)
        state = "published"
    else:
        raise HTTPException(status_code=409, detail={
            "code": "flow_draft_needs_admin",
            "message": "This draft has a step that writes; a Workspace admin other than its author publishes it."})
    await db.commit()
    return {"state": state, **await editor_view(db, user=user, flow_id=flow_id)}


__all__ = ["editor_view", "publish_draft", "require_editable", "save_draft"]
