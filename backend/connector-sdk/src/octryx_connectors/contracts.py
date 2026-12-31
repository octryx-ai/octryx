"""Check trusted native provider modules without invoking any operation."""

from __future__ import annotations

from collections.abc import Mapping
from importlib import import_module
from importlib.metadata import entry_points
from inspect import iscoroutinefunction, signature

from .provider import Provider

_EXPORTS = {
    "connections.signin": "KEY MODES LABELS",
    "knowledge.read_search": "SEARCH_PATH",
    "channels.reply": "COMMENT_TOOL",
    "workflow.start": "SOURCE PROJECT LABEL",
    "tools.catalog": "DOMAINS",
    "tools.groups": "ENTRIES",
    "tools.definitions": "DEFINITIONS",
    "connections.settings": "PRESET",
    "connections.descriptor": "DESCRIPTOR",
    "connections.errors": "SENTENCES",
    "connections.accounts": "PLATFORMS",
    "events.alert": "SOURCE",
    "knowledge.router": "router",
    "review.bot": "BOT COMMENTS",
    "review.events": "READER",
    "review.pull_requests": "SOURCE",
    "code_intelligence.repository": "HOST",
    "workflow.scm": "TOOLS REPOSITORY_FORM",
    "workflow.tickets": "WRITE_PREFIX ISSUE_KEY",
    "workflow.watch": "WATCH",
    "workflow.webhook": "EVENT FILTERS SOURCE SUBJECT TITLE",
    "workflow.documentation": "SPACE_SETTING CONNECTION_MISSING",
    "work.personal": "SOURCE_TYPE",
    "work.fields": "REASON_ALIASES",
}
_FUNCTIONS = {
    "knowledge.origin": (("container", 2, False),),
    "code_intelligence.evidence": (("locate", 3, False), ("read", 4, True), ("source_url", 1, False)),
    "channels.reply": (("decide", 1, False),),
    "knowledge.records": (("extract", 4, False),),
    "review.tickets": (("projects", 2, True), ("fetch", 3, True)),
    "review.specification": (("read_pages", 3, True),),
    "work.eligibility": (("has_acceptance", 1, False),),
    "work.personal": (("read_me", 3, True), ("choose_me", 4, True), ("clear_me", 3, True)),
    "workflow.webhook": (("read", 1, False),),
    "workflow.documentation": (("serve", 3, True), ("space_allowed", 2, False), ("body_digest", 1, False)),
}
_POLICY_FIELDS = {
    "AGENT_MARKERS", "AGENT_PRIORITY", "ADMIN_PRIORITY", "CLIENT_ID_FIELDS",
    "ALIASES", "CHANGE_ONLY", "CONFIG_KEYS", "DEFAULT_OBJECTS", "EFFECTS", "FAMILIES", "LABELS",
    "LIST_FIELDS", "MEMBERS", "OWNERS", "SATISFIES", "SHARED_TOOLS", "SUMMARY_DOMAINS", "SUMMARY_TOOLS",
    "SEED_BINDINGS", "ANALYSIS_TOOLS", "SEAT_ANALYSIS_TOOLS", "DELIVERY_TOOLS", "MONITOR_TYPES", "WORKER_CRITICAL",
    "WORKSPACE_TOOL", "WRITES", "WRITE_TARGETS",
}


def _function(owner, name: str, count: int, asynchronous: bool, **keywords) -> None:
    fn = getattr(owner, name, None)
    if not callable(fn) or iscoroutinefunction(fn) != asynchronous:
        raise ValueError(f"Expected {'async ' if asynchronous else ''}callable {name}")
    try:
        signature(fn).bind(*([None] * count), **keywords)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Incompatible signature for {name}") from error


def _names(owner, name: str) -> None:
    values = getattr(owner, name, None)
    if not isinstance(values, (tuple, list, set, frozenset)) or not all(
        isinstance(value, str) and value.strip() for value in values
    ):
        raise ValueError(f"Expected names in {name}")


def _knowledge(module, key: str) -> None:
    kind = getattr(module, "KIND", None)
    if getattr(kind, "kind", None) != key:
        raise ValueError("KIND must match its provider")
    _function(kind, "build", 1, False)
    _function(kind, "within", 2, False)
    if getattr(kind, "validate", None) is not None:
        _function(kind, "validate", 2, False)
    else:
        _function(kind, "configure", 1, False)
    if getattr(kind, "resolve", None) is not None:
        _function(kind, "resolve", 3, True)
    else:
        _function(kind, "connect", 1, False)


def _workflow(module) -> None:
    if not any(getattr(module, key, None) for key in ("CAPABILITIES", "CONDITIONS", "CONTEXT_KEYS")):
        raise ValueError("Missing workflow rules")
    if hasattr(module, "CAPABILITIES"):
        _names(module, "CAPABILITIES")
    if hasattr(module, "CONDITIONS"):
        if not isinstance(module.CONDITIONS, Mapping) or not all(
            isinstance(k, str) and k and isinstance(v, str) and v for k, v in module.CONDITIONS.items()
        ):
            raise ValueError("Invalid workflow CONDITIONS")
        _function(module, "matches", 2, False)
        _function(module, "observed", 4, True)
    if hasattr(module, "CONTEXT_KEYS") or hasattr(module, "run_context"):
        _names(module, "CONTEXT_KEYS")
        _function(module, "run_context", 1, False)


def _strings(items) -> bool:
    return isinstance(items, Mapping) and all(
        isinstance(value, str) and value.strip() for pair in items.items() for value in pair
    )


def _signin(module, key: str) -> None:
    if module.KEY != key or not isinstance(module.MODES, Mapping) or not module.MODES or not _strings(module.LABELS):
        raise ValueError("Invalid credential protocol")
    for mode, pair in module.MODES.items():
        if mode not in ("basic", "bearer_pat", "cloud_api_token", "oidc_client_credentials"):
            raise ValueError("Unsupported credential mode")
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError("Expected principal and secret fields")
        if (pair[0] is None) != (mode == "bearer_pat"):
            raise ValueError("Invalid principal field")
        for name in pair:
            if name is None:
                continue
            if not isinstance(name, str) or not name.startswith(key + "_") or not name.isidentifier():
                raise ValueError("Invalid credential field")
            if mode != "oidc_client_credentials" and name not in module.LABELS:
                raise ValueError("Missing credential field label")
    if hasattr(module, "url_problem"):
        _function(module, "url_problem", 1, False)
        if not getattr(module, "URL_ERROR", None):
            raise ValueError("Missing URL error code")


def _check(point: str, module, key: str) -> None:
    for name in _EXPORTS.get(point, "").split():
        if getattr(module, name, None) is None:
            raise ValueError(f"Missing export {name}")
    for name, count, asynchronous in _FUNCTIONS.get(point, ()):
        _function(module, name, count, asynchronous)
    if point == "connections.signin":
        _signin(module, key)
    elif point == "knowledge.records":
        if hasattr(module, "TICKET_TYPES"):
            _names(module, "TICKET_TYPES")
        for name, count in (("scoped_patterns", 1), ("matches_issue", 2)):
            if hasattr(module, name):
                _function(module, name, count, False)
    elif point == "knowledge.read_search":
        path = module.SEARCH_PATH
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("Expected an origin-relative search path")
    elif point == "knowledge.origin" and hasattr(module, "instance"):
        _function(module, "instance", 1, False)
    elif point == "knowledge.source":
        _knowledge(module, key)
    elif point == "workflow.rules":
        _workflow(module)
    elif point == "workflow.start":
        if module.SOURCE != key or not callable(getattr(module.PROJECT, "search", None)):
            raise ValueError("Invalid workflow start source or project pattern")
        _function(module, "read", 1, True, session=None, key=None)
        _function(module, "scope", 1, True, project_id=None, named_project=None, definition=None, item=None)
        _function(module, "create", 1, True, ticket=None, session=None, owner_id=None, description=None,
                  approval_id=None, user_message_id=None, progress=None)
        _function(module, "link", 1, True, ticket=None, user=None, project_id=None, item=None)
    elif point == "work.events":
        _names(module, "INCIDENT_TYPES")
        for name, count in (("desk_projects", 1), ("item_source", 2)):
            if hasattr(module, name):
                _function(module, name, count, False)
    elif point == "events.normalize":
        _function(module, "normalize", 1, False, watcher_scope={})
    elif point == "tools.policy":
        for name in ("SEAT_ANALYSIS_TOOLS", "ANALYSIS_TOOLS", "DELIVERY_TOOLS", "MONITOR_TYPES"):
            if hasattr(module, name):
                _names(module, name)
        if not _strings(getattr(module, "SEED_BINDINGS", {})):
            raise ValueError("Expected named seed bindings")
        if type(getattr(module, "WORKER_CRITICAL", False)) is not bool:
            raise ValueError("Expected boolean WORKER_CRITICAL")
        if not _POLICY_FIELDS.intersection(vars(module)):
            raise ValueError("No tool policy exports")
    elif point not in _EXPORTS and point not in _FUNCTIONS:
        raise ValueError("Unknown extension contract")


def validate_provider(spec: Provider, package: str) -> None:
    """Strict preflight of declared v1 hooks. Discovery remains lazy and version-selective."""
    if not isinstance(spec, Provider) or not all(word.isidentifier() for word in package.split(".")):
        raise ValueError("Invalid native provider")
    if spec.knowledge and spec.extension("knowledge.source"):
        raise ValueError("Duplicate Knowledge source")
    for extension in spec.extensions:
        try:
            if extension.version != 1:
                raise ValueError("Unsupported contract version")
            module = import_module(f"{package}.{extension.module}")
            _check(extension.point, module, spec.key)
            if extension.point == "tools.policy" and set(getattr(module, "SEAT_ANALYSIS_TOOLS", ())) - set(spec.mcp):
                raise ValueError("Seat tools must be declared MCP tools")
        except (ImportError, AttributeError, ValueError, TypeError) as error:
            raise ValueError(f"{spec.key}: {extension.point} v{extension.version}: {error}") from error


def check_installed(key: str | None = None) -> list[Provider]:
    """Load only trusted entry points selected for a deployment check."""
    result = {}
    tools = set()
    for entry in entry_points(group="octryx.providers"):
        if key is not None and key != entry.name:
            continue
        if entry.name in result:
            raise ValueError(f"Duplicate provider {entry.name}")
        spec = entry.load()
        if not isinstance(spec, Provider) or spec.key != entry.name:
            raise ValueError(f"Invalid provider entry point {entry.name}")
        validate_provider(spec, entry.module)
        for _, name, _ in spec.tools:
            if name in tools:
                raise ValueError(f"Duplicate tool {name}")
            tools.add(name)
        result[spec.key] = spec
    if key is not None and key not in result:
        raise ValueError("Provider is not installed")
    return list(result.values())
