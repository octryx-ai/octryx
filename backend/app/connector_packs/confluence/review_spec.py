"""Read linked pages under the workspace classification and space rules."""

from __future__ import annotations

import html
import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WorkflowRun, WorkItem
from app.services.pr_review_bot.spec_context import MAX_SECTIONS, relevant, sections

MAX_PAGES, MAX_PAGE_CHARS = 3, 8_000
_PAGE = re.compile(r"https?://[^\s)\]>\"']+?/wiki/[^\s)\]>\"']*?pages/(\d+)|[?&]pageId=(\d+)")
_TAG = re.compile(r"<[^>]+>")


def page_ids(text: str) -> list[str]:
    ids = []
    for match in _PAGE.finditer(text or ""):
        page = match.group(1) or match.group(2)
        if page and page not in ids:
            ids.append(page)
    return ids[:MAX_PAGES]


def page_text(content: str) -> list[tuple[str, str]]:
    marked = re.sub(r"<h([1-3])[^>]*>(.*?)</h\1>", lambda m: "\n" + "#" * int(m.group(1)) + " " + m.group(2) + "\n",
                    content or "", flags=re.IGNORECASE | re.DOTALL)
    plain = html.unescape(_TAG.sub(" ", marked))
    return sections(re.sub(r"[ \t]+", " ", plain))


async def _confidential(db: AsyncSession, project_id: str) -> bool:
    from app.models.security.data_classification import CLASSIFICATION_CONFIDENTIAL
    from app.services.model_gateway.data_policy.classification import classification_rank
    from app.services.model_gateway.data_policy.source import resolve_workspace_data_classification

    level = await resolve_workspace_data_classification(db, project_id=project_id)
    if not level.resolved:
        return True  # unknown counts as the strict case
    rank, strict = classification_rank(level.classification), classification_rank(CLASSIFICATION_CONFIDENTIAL)
    return rank is None or strict is None or rank >= strict


async def _own_spaces(db: AsyncSession, project_id: str) -> set[str]:
    from app.services.confluence_connector.access import normalize_space_rules
    from app.services.project.service import get_project_config

    config = await get_project_config(project_id, db)
    return {rule["space_key"].upper() for rule in normalize_space_rules(config) if rule.get("enabled", True)}


async def read_pages(db: AsyncSession, run: WorkflowRun, names: set[str]) -> tuple[list[dict[str, Any]],
                                                                                         list[str]]:
    from app.services.workflow_runs.platform.dispatch import dispatch_tool

    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    ids = page_ids(str(item.description or "")) if item is not None else []
    if not ids:
        return [], []
    strict = await _confidential(db, str(run.project_id))
    own = await _own_spaces(db, str(run.project_id)) if strict else set()
    found, notes = [], []
    for page in ids:
        read = await dispatch_tool(db, run, "get_confluence_page", {"page_id": page}, capability_class="read_only")
        result = dict(read.result or {}) if read.ok else {}
        if not read.ok or result.get("error"):
            notes.append(f"Confluence page {page} not readable")
            continue
        space = str(result.get("space_key") or "").upper()
        if strict and space not in own:
            notes.append(f"Confluence page {page} left out: space {space or '?'} is not this confidential "
                         "Workspace's own")
            continue
        text = relevant(page_text(str(result.get("content") or result.get("body") or "")), names, MAX_SECTIONS,
                        MAX_PAGE_CHARS)
        if text:
            found.append({"title": f"specification page '{str(result.get('title') or page)[:80]}' ({space})",
                          "text": text, "page": {"id": page, "title": result.get("title"), "space": space,
                                                 "url": result.get("url")}})
    return found, notes
