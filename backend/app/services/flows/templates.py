"""A template is a preset line of blocks: the daily brief reads its sources in order, writes one brief, asks before it
is used and may post it. A failed step stops the flow visibly instead of composing from half the sources."""

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

from ..workflow_runs.sources.contract import SourceContractError, is_known_source, normalized_query, source_is_external

DAILY_BRIEF = "daily_brief"
DAILY_BRIEF_INSTRUCTION = ("Write the daily brief for the team's stand-up: what happened yesterday, what is planned "
                           "today and who does what, problems and blockers, new customer requests. Short sections, "
                           "every point names its item.")
MAX_SOURCES = 8
_STEP = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def _refuse(message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": "flow_template_invalid", "message": message})


def _sources(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_SOURCES:
        raise _refuse(f"A flow reads from 1 to {MAX_SOURCES} sources.")
    seen: set[str] = set()
    sources = []
    for entry in raw:
        step, source = str((entry or {}).get("step") or ""), str((entry or {}).get("source") or "").strip()
        if not _STEP.match(step) or step in seen or not source:
            raise _refuse("Every source has its own step name (a-z, 0-9, _) and a source.")
        if not is_known_source(source):
            raise _refuse(f"No source named '{source}' is connected to this Workspace.")
        try:
            normalized_query(entry.get("query") or {})  # a query every run would refuse is refused now
        except SourceContractError as error:
            raise _refuse(f"The query of '{step}': {error}") from None
        seen.add(step)
        sources.append({"step": step, "title": str(entry.get("title") or step)[:120], "source": source,
                        "query": dict(entry.get("query") or {})})
    return sources


def _post_target(raw: Any) -> str | None:
    if raw in (None, {}):
        return None
    target = str(dict(raw).get("target") or "").strip() if isinstance(raw, dict) else ""
    if not target:
        raise _refuse("A post names the place to post to.")
    return target


def daily_brief_blocks(params: dict[str, Any]) -> list[dict[str, Any]]:
    sources = _sources(params.get("sources"))
    blocks = [{"id": item["step"], "kind": "gather", "title": item["title"], "source": item["source"],
               "query": item["query"]} for item in sources]
    blocks.append({"id": "compose", "kind": "compose",
                   "instruction": str(params.get("instruction") or DAILY_BRIEF_INSTRUCTION).strip()[:2000]})
    approve = params.get("approval", True) is not False
    target = _post_target(params.get("post"))
    if target and not approve and any(source_is_external(item["source"]) for item in sources):
        # Never added silently: the person chose no approval, so the flow is refused and says why.
        raise HTTPException(status_code=422, detail={
            "code": "flow_post_needs_approval",
            "message": "A brief that reads customer content is seen by a person before it is posted: keep the "
                       "approval step."})
    if approve:
        blocks.append({"id": "approve", "kind": "approval", "question": "Use this brief?"})
    if target:
        blocks.append({"id": "post", "kind": "post", "target": target})
    return blocks


def daily_brief_definition(params: dict[str, Any]) -> dict[str, Any]:
    from .blocks import compile_blocks

    return compile_blocks(daily_brief_blocks(params))


TEMPLATES = {DAILY_BRIEF: daily_brief_definition}


def template_definition(template: str, params: dict[str, Any]) -> dict[str, Any]:
    builder = TEMPLATES.get(template)
    if builder is None:
        raise _refuse(f"Unknown flow template '{template}'.")
    return builder(params)


__all__ = ["DAILY_BRIEF", "TEMPLATES", "template_definition"]
