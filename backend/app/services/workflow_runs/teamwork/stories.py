"""The coordinator splits an epic into stories; the server creates them."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import User, WorkflowRun
from ....models.runtime.secure_work import WorkItem
from ..epic_chain import STORIES_KEY, STORY_WORKFLOW_KEY
from ..failure import NO_TICKET_PROVIDER, ticket_provider
from ..platform.availability import TICKETS, capability_installed
from ..platform.dispatch import (
    APPROVAL_PENDING,
    CLASS_NOT_CONFIGURED,
    FAILED,
    SUCCEEDED,
    ToolOutcome,
    dispatch_tool,
)
from ..platform.external_writes import confirm
from ..platform.story_writes import (
    OUTPUT_KIND,
    PROGRESS_KEY,
    created_stories,
    epic_children,
    interrupted_splits,
    open_stories,
    planned_stories,
    split_started,
    story_slot,
)
from ..records import lock_run

DEFAULT_ISSUE_TYPE = "Story"
PLATFORM_STORY_TYPE = "task"  # platform items know no "story" type


def _text(value: Any) -> str:
    return str(value or "").strip()


def _texts(value: Any) -> list[str]:
    return [text for entry in value if (text := _text(entry))] if isinstance(value, list) else []


def validate_story_plan(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    stories_raw = raw.get("stories") if isinstance(raw, dict) else None
    if not isinstance(stories_raw, list) or not stories_raw:
        return {"stories": []}, ["stories: at least one story, in build order"]
    stories: list[dict[str, Any]] = []
    problems: list[str] = []
    seen: dict[str, int] = {}
    for index, entry in enumerate(stories_raw, start=1):
        entry = entry if isinstance(entry, dict) else {}
        story = {"title": _text(entry.get("title")), "goal": _text(entry.get("goal")),
                 "criteria": _texts(entry.get("criteria")), "spec_sections": _texts(entry.get("spec_sections")),
                 "depends_on_titles": _texts(entry.get("depends_on_titles"))}
        name = story["title"] or f"#{index}"
        if not story["title"]:
            problems.append(f"story {index}: title is required")
        elif story["title"].casefold() in seen:
            problems.append(f"story {index}: title '{story['title']}' is used twice")
        if not story["criteria"]:
            problems.append(f"story '{name}': at least one acceptance criterion")
        for title in story["depends_on_titles"]:
            if title.casefold() not in seen:
                problems.append(f"story '{name}': depends on '{title}', which is no story before it")
        if story["title"]:
            seen.setdefault(story["title"].casefold(), index)
        stories.append(story)
    return {"stories": stories}, problems


def story_description(story: dict[str, Any]) -> str:
    parts = [story.get("goal") or ""]
    if story.get("criteria"):
        parts.append("Acceptance criteria:\n" + "\n".join(f"- {item}" for item in story["criteria"]))
    if story.get("spec_sections"):
        parts.append("Specification sections:\n" + "\n".join(f"- {item}" for item in story["spec_sections"]))
    if story.get("depends_on_titles"):
        parts.append("Builds on: " + ", ".join(story["depends_on_titles"]))
    return "\n\n".join(part for part in parts if part).strip()


def _progress(run: WorkflowRun, created: dict[str, str]) -> None:
    run.context = {**dict(run.context or {}), PROGRESS_KEY: {"created": dict(created)}}


def _record(run: WorkflowRun, keys: list[str], params: dict[str, Any], created: dict[str, str]) -> None:
    _progress(run, created)
    context = dict(run.context or {})
    context[STORIES_KEY] = keys
    chosen = _text(params.get("story_workflow"))
    if chosen and not _text(context.get(STORY_WORKFLOW_KEY)):
        context[STORY_WORKFLOW_KEY] = chosen  # the definition's default; a run's own choice stays
    run.context = context


def _no_provider() -> ToolOutcome:
    return ToolOutcome(FAILED, reason=NO_TICKET_PROVIDER, failure_class=CLASS_NOT_CONFIGURED)


async def _adopt_earlier(db: AsyncSession, run: WorkflowRun, epic: WorkItem, stories: list[dict[str, Any]],
                         splits: list[WorkflowRun], children: list[WorkItem],
                         issue_type: str) -> tuple[ToolOutcome | None, dict[str, str]]:
    tickets = ticket_provider()
    # Every open write is settled before anything is created: another plan may word the same story differently.
    found: dict[str, tuple[str, str]] = {}  # by casefolded title, as a plan tells its stories apart
    unnamed: list[str] = []
    for earlier in splits:
        titles = {story_slot(epic.source_key, story["title"]): story["title"]
                  for story in [*stories, *planned_stories(earlier)]}
        for title, key in created_stories(earlier).items():
            found.setdefault(title.casefold(), (title, key))
        for slot, intent in open_stories(earlier).items():
            key = _text(dict(intent.get("receipt") or {}).get("ticket_id"))
            if not key:
                if tickets is None:
                    return _no_provider(), {}
                known = await tickets.find_issue(db, run, intent)
                if not known.ok:
                    return known, {}
                key = _text(known.result.get("ticket_id"))
                await lock_run(db, earlier)
                confirm(earlier, slot, receipt={"ticket_id": key})
            if slot in titles:
                found.setdefault(titles[slot].casefold(), (titles[slot], key))
            else:
                unnamed.append(key)
    planned = {story["title"].casefold() for story in stories}
    missing = [f"{key} '{title}'" for name, (title, key) in found.items() if name not in planned] + unnamed
    if missing:
        label = tickets.LABEL if tickets is not None else "existing"
        return ToolOutcome(FAILED, reason="an earlier run already created stories of this epic that the plan does not "
                                          f"name: {', '.join(missing)}; plan them under their {label} titles"), {}
    created: dict[str, str] = {}
    by_title = {child.title.casefold(): str(child.source_key) for child in reversed(children)}
    for story in stories:
        name = story["title"].casefold()
        if name not in found and name in by_title:
            created[story["title"]] = by_title[name]  # the rest of the split was added in the tracker itself
        elif (match := found.get(name)) is not None:
            item = await _insert_or_synced(db, _story_item(epic, story, match[1], issue_type), epic)
            created[story["title"]] = str(item.source_key)
    return None, created


def _story_item(epic: WorkItem, story: dict[str, Any], key: str, issue_type: str,
                source_id: str | None = None) -> WorkItem:
    return WorkItem(project_id=epic.project_id, sync_config_id=epic.sync_config_id, source_type=epic.source_type,
                    source_instance=epic.source_instance, source_id=source_id,
                    source_project_key=epic.source_project_key, source_key=key, title=story["title"][:500],
                    description=story_description(story) or None, issue_type=issue_type, parent_key=epic.source_key,
                    epic_key=epic.source_key, work_state="intake")


async def _tracker_story(db: AsyncSession, run: WorkflowRun, epic: WorkItem, story: dict[str, Any],
                         issue_type: str) -> tuple[ToolOutcome, WorkItem | None]:
    tickets = ticket_provider()
    if tickets is None:
        return _no_provider(), None
    outcome = await tickets.create_story(db, run, epic, title=story["title"], description=story_description(story),
                                         issue_type=issue_type, dispatch_tool=dispatch_tool)
    key = _text(outcome.result.get("ticket_id")) if outcome.ok else ""
    if not key:
        return outcome, None
    item = _story_item(epic, story, key, issue_type, _text(outcome.result.get("id")) or None)
    return outcome, await _insert_or_synced(db, item, epic)


async def _insert_or_synced(db: AsyncSession, item: WorkItem, epic: WorkItem) -> WorkItem:
    # The tracker sync can insert the same key between the ticket creation and this insert; a row of another
    # Workspace is never touched.
    from ...secure_work.workspace_immutable import insert_source_item

    synced = await insert_source_item(db, item)
    if synced is item:
        return item
    synced.epic_key = synced.epic_key or epic.source_key
    synced.parent_key = synced.parent_key or epic.source_key
    await db.flush()
    return synced


async def _platform_story(db: AsyncSession, run: WorkflowRun, epic: WorkItem, story: dict[str, Any]) -> WorkItem:
    from ...secure_work.platform_items import create_platform_work_item

    requester = await db.get(User, run.requested_by)
    return await create_platform_work_item(db, current_user=requester, project_id=epic.project_id,
                                           title=story["title"], description=story_description(story),
                                           issue_type=PLATFORM_STORY_TYPE, epic_key=epic.source_key)


async def create_stories(db: AsyncSession, run: WorkflowRun, params: dict[str, Any]) -> ToolOutcome:
    from ...secure_work.platform_items import is_platform_work_item

    epic = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    if epic is None or _text(epic.issue_type).lower() != "epic":
        return ToolOutcome(FAILED, reason="the run's Work item is no epic: nothing to split into stories")
    if epic.project_id != run.project_id:
        return ToolOutcome(FAILED, reason="the epic belongs to another Workspace than the run")
    created = created_stories(run)
    children = await epic_children(db, epic)
    started = split_started(run)
    splits = [] if started else await interrupted_splits(db, run, children)
    if children and not started and not splits:
        keys = [str(child.source_key) for child in children]
        _record(run, keys, params, created)
        return ToolOutcome(SUCCEEDED, {"status": "adopted", "stories": keys})
    stories = planned_stories(run)
    if not stories:
        return ToolOutcome(FAILED, reason="no story plan was submitted in this run")
    issue_type = _text(params.get("issue_type")) or DEFAULT_ISSUE_TYPE
    missing = splits or any(story["title"] not in created for story in stories)
    if missing and not is_platform_work_item(epic) and not capability_installed(TICKETS):
        return _no_provider()
    if splits:
        blocked, created = await _adopt_earlier(db, run, epic, stories, splits, children, issue_type)
        if blocked is not None:
            return blocked
        _progress(run, created)  # all of them before the first send commits
    for story in stories:
        if story["title"] in created:
            continue
        if is_platform_work_item(epic):
            item = await _platform_story(db, run, epic, story)
        else:
            outcome, item = await _tracker_story(db, run, epic, story, issue_type)
            if item is None:
                if outcome.state == APPROVAL_PENDING or not outcome.ok:
                    return outcome
                return ToolOutcome(FAILED, outcome.result,
                                   f"the ticket provider answered no key for '{story['title']}'")
        created[story["title"]] = str(item.source_key)
        # The next story's send commits: a retry or a granted approval then creates only the rest.
        _progress(run, created)
    keys = [created[story["title"]] for story in stories]
    _record(run, keys, params, created)
    return ToolOutcome(SUCCEEDED, {"status": "created", "stories": keys})


__all__ = ["OUTPUT_KIND", "PROGRESS_KEY", "create_stories", "story_description", "validate_story_plan"]
