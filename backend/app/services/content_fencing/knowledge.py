"""Knowledge results and live connector reads reach a model fenced as untrusted data; metadata stays outside."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from app import provider_policy

from ...fence_marks import LIVE_NOTICE_LEAD, NOTICE_FIELD, NOTICE_LEAD, knowledge_notice, unfence_text
from .untrusted import fenced_untrusted, new_fence

# Values under these keys are text a source (or an extraction from it) wrote. Everything else - titles, links,
# cite_as, keys, ids, revisions, scores, states, the platform's own notices - is metadata and stays outside.
RETRIEVED_TEXT_FIELDS = frozenset({
    "text", "content", "snippet", "excerpt", "body", "summary", "description", "fact", "statement", "context",
    "global_answer", "answer",
})

# Every tool that returns retrieved Knowledge to a model, with the extra text fields of its own shape.
KNOWLEDGE_RETRIEVAL_TOOLS: dict[str, frozenset[str]] = {
    "knowledge_search": frozenset({"source_entity", "target_entity"}),
    "knowledge_read": frozenset(),
    "knowledge_changes": frozenset(),
    "knowledge_code_impact": frozenset({"at"}),  # "path:line value" of the scanned code
    "memory_recall": frozenset(),
    **dict.fromkeys(provider_policy.entries("FENCED_READS"), frozenset()),
    "graph_neighbors": frozenset(),
    "ops_chain": frozenset(),
    "config_vs_manual": frozenset({"value", "compared_value", "default"}),
    "entity_search": frozenset(),
    "entity_neighbors": frozenset(),
    "knowledge_retrieve": frozenset({"source_entity", "target_entity", "from", "to", "display_name", "subject"}),
    "query_document_knowledge": frozenset(),
    "search_engineering_knowledge": frozenset(),
    "get_repository_patterns": frozenset(),
    "get_vulnerability_fix_knowledge": frozenset(),
    "get_pipeline_failure_patterns": frozenset(),
    "get_reviewer_expertise": frozenset(),
    "engineering_pack_search": frozenset(),
    "engineering_pack_retrieve": frozenset(),
    "engineering_pack_get": frozenset(),
    "engineering_pack_resolve_for_task": frozenset(),
}

# Live reads of a connected system: a ticket, page, record, web
# page or REST answer is third-party text as much as a synced one. Their shapes vary (an incident record carries any
# table's fields, a REST answer any JSON), so the rule is inverted: EVERY string value is fenced except the metadata
# under :data:`LIVE_METADATA_KEYS` (ids, keys, links, ``cite_as``/``source_url``, states, dates, the platform's own
# fields), which stay outside so a citation, a link and the next call's arguments still work.
LIVE_CONNECTOR_READS = frozenset({
    *provider_policy.entries("LIVE_READS"),
    "web_fetch", "web_search",
})
# Every Custom REST operation (``rest_connector``), and a published flow called as a tool (``run_flow_*``): the flow's
# own output is unfenced at its exit, but handed back to the calling model it is that model's INPUT again.
LIVE_TOOL_PREFIXES = ("rest__", "run_flow_")
LIVE_METADATA_KEYS = frozenset({
    "id", "key", "keys", "ticket_id", "issue_key", "page_id", "space_key", "sys_id", "number", "table", "url", "link",
    "links", "href", "self", "source_url", "cite_as", "web_url", "html_url", "status", "state", "priority",
    "issue_type", "resolution", "created", "updated", "updated_on", "sys_updated_on", "created_on", "due_date",
    "version", "api_version", "provider", "connection", "count", "total", "status_code", "http_status", "next_cursor",
    "content_type", "length", "truncated", "run", "dropped_out_of_scope", "operation", "tool", "code", "source",
    "source_kind", "kind", "type", "parent", "fix_versions", "affected_versions", "story_points", "labels",
    "components",
    # Like the Knowledge fence: titles and who wrote or holds an item stay outside (a citation names them).
    "title", "name", "display_name", "author", "assignee", "assigned_to", "reporter", "space", "space_name",
    # The platform's own answer fields around a read (web search policy, refusals, counts), not the system's text.
    "reason", "mode", "workspace_search_mode", "dropped", "query", "message_code",
})


def is_live_connector_read(tool_name: str) -> bool:
    name = _canonical(tool_name)
    return name in LIVE_CONNECTOR_READS or name.startswith(LIVE_TOOL_PREFIXES)


LIVE_METADATA_SUFFIXES = ("_id", "_ids", "_key", "_keys", "_url", "_urls", "_title", "_name", "_at", "_on", "_date",
                          "_count", "_version", "_number", "_type", "_status", "_state")


def _metadata_key(key: str | None) -> bool:
    name = str(key or "").lower()
    return name in LIVE_METADATA_KEYS or name.endswith(LIVE_METADATA_SUFFIXES)


def _fence_live_value(value: Any, fence: str, key: str | None) -> Any:
    if isinstance(value, str):
        return fenced_untrusted(key or "value", value, fence) if value and not _metadata_key(key) else value
    if isinstance(value, Mapping):
        if _metadata_key(key):  # a metadata object (``parent``, ``run``, ``links``) stays as it is
            return value
        return {name: _fence_live_value(item, fence, str(name)) for name, item in value.items()}
    if isinstance(value, list | tuple):
        if _metadata_key(key):
            return value
        return [_fence_live_value(item, fence, key) for item in value]
    return value


_FENCED = re.compile(
    r"\A<<<(?P<label>[^\n]*) (?P<fence>[0-9a-f]{16})>>>\n(?P<body>.*)\n<<<end (?P=label) (?P=fence)>>>\Z", re.DOTALL
)


def _canonical(tool_name: str) -> str:
    return str(tool_name or "")


def is_knowledge_retrieval(tool_name: str) -> bool:
    return _canonical(tool_name) in KNOWLEDGE_RETRIEVAL_TOOLS


def _already_fenced(result: Mapping[str, Any]) -> bool:
    # A chat parity tool runs the MCP handler (fenced there) and then passes the chat's own check: fence once.
    notice = result.get(NOTICE_FIELD)
    return isinstance(notice, str) and notice.startswith((NOTICE_LEAD, LIVE_NOTICE_LEAD))


def _fence_value(value: Any, fields: frozenset[str], fence: str, key: str | None) -> Any:
    if isinstance(value, str):
        return fenced_untrusted(key, value, fence) if key in fields and value else value
    if isinstance(value, Mapping):
        return {name: _fence_value(item, fields, fence, str(name)) for name, item in value.items()}
    if isinstance(value, list | tuple):
        # A list of strings under a text field is text item by item; a list of objects is walked.
        return [_fence_value(item, fields, fence, key) for item in value]
    return value


def fence_knowledge_result(tool_name: str, result: Any) -> Any:
    if not isinstance(result, Mapping) or result.get("error") or _already_fenced(result):
        return result
    if is_live_connector_read(tool_name):
        fence = new_fence()
        fenced = {name: _fence_live_value(item, fence, str(name)) for name, item in result.items()
                  if name != NOTICE_FIELD}
        return {**fenced, NOTICE_FIELD: knowledge_notice(fence, LIVE_NOTICE_LEAD)}
    if not is_knowledge_retrieval(tool_name):
        return result
    fence = new_fence()
    fields = RETRIEVED_TEXT_FIELDS | KNOWLEDGE_RETRIEVAL_TOOLS[_canonical(tool_name)]
    fenced = {name: _fence_value(item, fields, fence, str(name)) for name, item in result.items()
              if name != NOTICE_FIELD}
    return {**fenced, NOTICE_FIELD: knowledge_notice(fence)}


# Never cuts the end marker off: the model would read the rest of the result as part of the fenced data.
def shorten_fenced(value: Any, max_chars: int) -> tuple[str, bool]:
    text = str(value or "")
    match = _FENCED.match(text)
    if match is None:
        return text[:max_chars], len(text) > max_chars
    body = match.group("body")
    if len(body) <= max_chars:
        return text, False
    return fenced_untrusted(match.group("label"), body[:max_chars], match.group("fence")), True


def unfence_html(text: str) -> str:
    if not isinstance(text,
                      str) or ("<<<" not in text and "&lt;&lt;&lt;" not in text and "Untrusted data from" not in text):
        return text
    escaped = re.compile(r"&lt;&lt;&lt;(?:end )?[^&\n]{0,80} [0-9a-f]{16}&gt;&gt;&gt;")
    return unfence_text(escaped.sub("", text)) if "&lt;&lt;&lt;" in text else unfence_text(text)


__all__ = [
    "KNOWLEDGE_RETRIEVAL_TOOLS",
    "LIVE_CONNECTOR_READS",
    "LIVE_METADATA_KEYS",
    "RETRIEVED_TEXT_FIELDS",
    "fence_knowledge_result",
    "is_knowledge_retrieval",
    "is_live_connector_read",
    "shorten_fenced",
    "unfence_html",
]
