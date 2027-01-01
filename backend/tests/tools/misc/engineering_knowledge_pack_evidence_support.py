"""A Java pack draft with real archived evidence, made through the build tool; only the download itself is replaced."""

from __future__ import annotations

import dataclasses
from typing import Any

from app.services.engineering_knowledge import source_ingestion
from app.tools.context import ToolContext
from app.tools.registry import execute_tool
from tests.tools.misc.engineering_knowledge_search_tools_support import _context

VERSIONS = {"source_versions": {"java": "21"}, "target_versions": {"java": "25"}}
CONTENT = (
    "Migrate from Java 21 to Java 25 only after you review the removed APIs, update the Maven and Gradle build tooling "
    "and verify the runtime behaviour of the migrated service against the archived official sources."
)
_PAGE = """# Java 25 {key}

- Java 25 language features and API changes arrive as JEPs and need a source compatibility review before use.
- Migration from Java 21 to Java 25 requires a check of removed and deprecated APIs before compiling the code.
- Maven and Gradle build tooling must set the compiler --release flag to 25 for every migrated module.
- Runtime performance changes cover GC, AOT and JFR profiling; security changes cover crypto, JNI and Unsafe.
"""
# Too short to hold a fact: the build keeps the pack a draft, because the item of this source cites nothing.
_THIN_SOURCE = "oracle-java-25-api"


def serve_sources(monkeypatch, *, thin: str = _THIN_SOURCE) -> None:
    async def fetch(spec, *, max_download_bytes):
        page = "# Java 25 API\n" if spec.source_key == thin else _PAGE.format(key=spec.source_key)
        return page.encode(), spec.source_uri, {"content-type": "text/markdown"}

    monkeypatch.setattr(source_ingestion, "_fetch_url", fetch)


def workspace_context(db, tmp_path, user_id: str, workspace_id: str | None = None) -> ToolContext:
    context = _context(db, tmp_path, user_id)
    if workspace_id is None:
        return context
    return dataclasses.replace(context, project_ids=[workspace_id], project_config={"project_id": workspace_id})


async def built_draft(context: ToolContext) -> dict[str, Any]:
    # The draft as engineering_pack_get returns it, with its sources, items and citable facts.
    built = await execute_tool("build_engineering_knowledge_pack", dict(VERSIONS), context)
    assert built["status"] == "blocked" and built["archived_source_count"] == 6, built
    read = await execute_tool(
        "engineering_pack_get", {"pack_version_id": built["pack_version_id"], "max_items": 50}, context
    )
    assert read["pack"]["status"] == "draft" and len(read["pack"]["items"]) == 6, read
    return read["pack"]


def cited_item(draft: dict[str, Any], *fact_ids: Any, key: str = "java25-guidance", **changes: Any) -> dict[str, Any]:
    return {"pack_version_id": draft["pack_version_id"], "item_key": key, "title": "Java 25 guidance",
            "summary": "Review, update and verify.", "content": CONTENT, "tags": ["java"], "triggers": ["java 25"],
            "version_scope": {"java": "25"}, "evidence_fact_ids": list(fact_ids), **changes}


async def cite_every_item(context: ToolContext, draft: dict[str, Any]) -> None:
    fact = draft["evidence_facts"][0]["fact_id"]
    for item in draft["items"]:
        saved = await execute_tool("pack_draft_add_item", cited_item(draft, fact, key=item["item_key"]), context)
        assert saved.get("updated") is True, saved


async def submitted_pack(context: ToolContext) -> str:
    draft = await built_draft(context)
    await cite_every_item(context, draft)
    submitted = await execute_tool("pack_draft_finalize", {"pack_version_id": draft["pack_version_id"]}, context)
    assert submitted["status"] == "pending_review", submitted
    return draft["pack_version_id"]


__all__ = ["CONTENT", "VERSIONS", "built_draft", "cite_every_item", "cited_item", "serve_sources", "submitted_pack",
           "workspace_context"]
