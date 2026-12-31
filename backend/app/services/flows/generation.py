"""A flow from words: one model call per attempt (at most three, each refusal fed back) turns a description
into a line of blocks. Nothing is published; what no connected source covers comes back as named gaps."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from .blocks import BlockSpec, block_specs, compile_blocks
from .generation_prompt import SYSTEM, read_answer, user_message

DISPATCH_OWNER = "flow_generate"
MAX_ATTEMPTS = 3
MAX_TERMS = 20
SHAPE_REFUSED = "Answer with one JSON object with blocks, gaps, schedule and when, as the rules say."


class GenerationFailedError(Exception):
    # An admitted model that did not answer in the middle of the attempts (the calls made so far stay recorded).
    pass


def offered(spec: BlockSpec) -> bool:
    # A choice the model is never shown (a place to post) is the person's in the editor; only sources are listed.
    from .builtin_blocks import SOURCES_OPTIONS

    return all(field.kind != "choice" or field.options_path == SOURCES_OPTIONS for field in spec.fields)


def line_problem(blocks: list[dict[str, Any]], connected: set[str], kinds: set[str]) -> str | None:
    from ..flow_definitions import validate_flow_definition

    unlisted = sorted({str(block.get("kind") or "") for block in blocks} - kinds)
    if unlisted:
        return (f"Not a block kind here: {', '.join(unlisted)}. Use only the listed kinds; name what is missing in "
                "gaps.")
    unconnected = sorted({str(block.get("source") or "") for block in blocks if block.get("kind") == "gather"}
                         - connected)
    if unconnected:
        return (f"Not a connected source here: {', '.join(unconnected)}. Use only the listed sources; name what is "
                "missing in gaps.")
    try:
        report = validate_flow_definition(compile_blocks(blocks))
    except HTTPException as error:
        return str(dict(error.detail).get("message") if isinstance(error.detail, dict) else error.detail)
    return None if report["valid"] else str(report["errors"][0]["message"])


def _schedule(read: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
    # The model's schedule passes the scheduler's own check and must ever fire; otherwise the person picks one.
    from ...scheduler.dispatch.cron_schedule import check_cron_syntax
    from ...time_utils import utc_now_aware

    schedule = dict(read or {}).get("schedule")
    if not schedule:
        return None, None
    zone = schedule.get("timezone")
    expression = f"TZ={zone} {schedule['cron']}" if zone else schedule["cron"]
    trigger, problem = check_cron_syntax(expression)
    if problem is None and trigger is not None and trigger.get_next_fire_time(None, utc_now_aware()) is not None:
        return schedule, None
    return None, {"need": f"the schedule '{expression}'"[:300],
                  "missing": problem.message if problem is not None else "a schedule that ever runs"}


Ask = Callable[[str, str], Awaitable[Any]]  # (system, user) -> the model's answer object


def description_terms(entries: list[dict[str, Any]], description: str) -> list[dict[str, Any]]:
    from ..workspace_settings.glossary import lookup, usable_mapping

    return [{"term": entry["term"], "definition": entry.get("definition") or "",
             "synonyms": entry.get("synonyms") or [],
             **({"maps_to": mapping} if (mapping := usable_mapping(entry)) else {})}
            for entry in lookup(entries, description)][:MAX_TERMS]


def when_problem(when: list[dict[str, Any]], types: list[Any]) -> tuple[list[dict[str, Any]], str | None]:
    # The same checks set_when applies, so a proposal the person takes is never refused for its shape.
    from .trigger_when import MAX_WHEN, binding_of

    if len(when) > MAX_WHEN:
        return [], f"A flow starts on at most {MAX_WHEN} kinds of change."
    bindings = []
    for raw in when:
        try:
            bindings.append(binding_of(types, raw))
        except HTTPException as error:
            said = dict(error.detail).get("message") if isinstance(error.detail, dict) else error.detail
            return [], (f"{said} Use only the listed when_types and their filterable fields; name what is missing in "
                        "gaps.")
    return bindings, None


async def attempt_line(ask: Ask, *, description: str, sources: list[dict[str, Any]],
                       terms: list[dict[str, Any]] = (), when_types: list[Any] = ()) -> dict[str, Any]:
    # The product and its measurement (tools/eval/flowgen) run exactly this loop.
    from ..workflow_runs.sources.contract import is_known_source, registered_source

    kinds = [spec.view() for spec in block_specs() if offered(spec)]
    connected = {source["key"] for source in sources}
    # Each source says what it lists, so "failed builds" finds the source that has them.
    sources = [{**source, "lists": registered_source(source["key"]).lists,
                "query_fields": registered_source(source["key"]).query_fields}
               if is_known_source(source["key"]) else source for source in sources]
    listed = [item.view() for item in when_types]
    refused, read, attempt, when = None, None, 0, []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        read = read_answer(await ask(SYSTEM, user_message(description, kinds, sources, refused, terms=terms,
                                                          when_types=listed)))
        refused = SHAPE_REFUSED if read is None else (
            line_problem(read["blocks"], connected, {kind["kind"] for kind in kinds}) if read["blocks"] else None)
        if refused is None:
            when, refused = when_problem(read["when"], list(when_types))
        if refused is None:
            break
    valid = refused is None
    schedule, unusable = _schedule(read) if valid else (None, None)
    return {"blocks": compile_blocks(read["blocks"])["blocks"] if valid and read and read["blocks"] else [],
            "gaps": [*((read or {}).get("gaps") or []), *([unusable] if unusable else [])], "schedule": schedule,
            "when": when if valid else [],
            "attempts": attempt, "valid": valid, "problem": refused}


async def gateway_ask(db: AsyncSession, *, user: User, workspace_id: str, session_id: str) -> Ask:
    from ..model_catalog.not_cleared import ModelNotClearedError
    from ..workflow_runs.model_usage import record_model_usage
    from ..workflow_runs.review.admitted_model import admitted_review_model
    from ..workflow_runs.review.model import ReviewContentRefusedError, ReviewModelUnavailableError
    from .generation_refusals import model_not_cleared

    try:
        model = await admitted_review_model(db, workspace_id, DISPATCH_OWNER)
    except ModelNotClearedError as error:
        raise model_not_cleared(error.refused) from None

    async def ask(system: str, message: str) -> Any:
        try:
            answered = await model.answer(system=system, user=message)
        except ReviewContentRefusedError:
            raise  # every runtime would refuse it: named, not "try again"
        except ReviewModelUnavailableError:
            raise GenerationFailedError from None
        await record_model_usage(db, session_id=session_id, user_id=user.id, usage=answered.usage, owner=DISPATCH_OWNER,
                                 request_id=f"{DISPATCH_OWNER}:{uuid.uuid4().hex}")
        return answered.answer

    return ask


async def generate_line(db: AsyncSession, *, user: User, workspace_id: str, description: str,
                        sources: list[dict[str, Any]], session_id: str, use_seat: bool = False,
                        terms: list[dict[str, Any]] = ()) -> dict[str, Any]:
    from .generation_ask import generation_ask
    from .trigger_catalog import bindable_types

    ask = await generation_ask(db, user=user, workspace_id=workspace_id, session_id=session_id, use_seat=use_seat)
    return await attempt_line(ask, description=description, sources=sources, terms=terms,
                              when_types=await bindable_types(db, workspace_id))


async def _edited_flow_starts_on_change(db: AsyncSession, user: User, workspace_id: str, flow_id: str) -> bool:
    from .editor import require_editable
    from .store import steward
    from .trigger_match import when_of

    if not flow_id:
        return False
    task = await steward(db, user, flow_id)
    if task.project_id != workspace_id:
        raise HTTPException(status_code=404, detail={"code": "flow_not_found", "message": "No such flow."})
    await require_editable(db, task)  # before any model call: a flow changed elsewhere is not drafted over
    return bool(when_of(task))


async def generate_flow(db: AsyncSession, *, user: User, payload: dict[str, Any]) -> dict[str, Any]:
    from ..flow_access.authoring import require_flow_author
    from ..workflow_runs.records import ORIGIN_FLOW, new_machine_session
    from ..workflow_runs.review.model import ReviewContentRefusedError, ReviewModelUnavailableError
    from ..workspace_settings.glossary import checked_entries
    from .generation_refusals import FlowGenerationRefusedError
    from .sources import offered_sources, sources_view

    project = await require_flow_author(db, user, str(payload.get("workspace_id") or ""))
    description = str(payload.get("description") or "").strip()
    if not description:
        raise HTTPException(status_code=422, detail={"code": "flow_description_required",
                                                     "message": "Describe what the flow should do."})
    use_seat = payload.get("use_seat", False)
    if not isinstance(use_seat, bool):
        raise HTTPException(status_code=422, detail={"code": "flow_use_seat_invalid",
                                                     "message": "use_seat is true or false."})
    flow_id = str(payload.get("flow_id") or "")
    starts_on_change = await _edited_flow_starts_on_change(db, user, project.id, flow_id)
    sources = offered_sources(await sources_view(db, project), starts_on_change=starts_on_change)
    terms = description_terms(await checked_entries(db, project), description)
    session = await new_machine_session(db, user, project.id, origin=ORIGIN_FLOW)
    try:
        generated = await generate_line(db, user=user, workspace_id=project.id, description=description,
                                        sources=sources, session_id=session.id, use_seat=use_seat,
                                        terms=terms)
    except ReviewContentRefusedError as refused:
        await db.commit()
        raise HTTPException(status_code=422, detail={
            "code": "flow_description_refused", "policies": list(refused.policies),
            "message": "The Workspace's content handling refused the description: "
                       + (", ".join(refused.policies) or "a content policy")}) from None
    except ReviewModelUnavailableError:
        raise HTTPException(status_code=409, detail={
            "code": "flow_generation_unavailable",
            "message": "No model is set up for this Workspace; build the flow block by block instead."}) from None
    except GenerationFailedError:
        await db.commit()  # the calls that were made stay recorded
        raise HTTPException(status_code=503, detail={
            "code": "flow_generation_failed", "message": "The model did not answer; try again."}) from None
    except FlowGenerationRefusedError as refused:
        if not refused.after_calls:
            await db.delete(session)  # a refusal before any recorded call leaves no session behind
        await db.commit()  # the calls that were made stay recorded
        raise HTTPException(status_code=refused.status, detail=refused.detail) from None
    await db.commit()
    if flow_id and generated["valid"] and generated["blocks"]:
        from .editor import save_draft

        # Saved as the flow's draft, never published: its author reviews it in the editor first. The When stays a
        # proposal: set_when changes the running flow at once, so only the person's own click arms a trigger.
        generated["editor"] = await save_draft(db, user=user, flow_id=flow_id, blocks=generated["blocks"])
    return generated


__all__ = ["DISPATCH_OWNER", "MAX_ATTEMPTS", "GenerationFailedError", "attempt_line", "gateway_ask", "generate_flow",
           "description_terms", "generate_line", "line_problem"]
