"""Run against trusted, locally built wheels in a fresh host interpreter."""

import argparse
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path


def verify(backend: Path, root: Path, mode: str, keys: list[str]) -> None:
    import app.connector_registry as registry

    registry.PACKS = root / "empty"
    import app.connector_packs as host

    stubs = root / "stubs"
    stubs.mkdir()
    shutil.copyfile(backend / "app/connector_packs/settings.py", stubs / "settings.py")
    host.__path__ = [str(stubs)]
    import app.main
    from app.services.workflow_runs.platform.catalog import ACTIONS

    assert any(k.startswith("jira.") for k in ACTIONS) == ("jira" in keys)
    from importlib.util import find_spec

    from app.services.connections.catalog import connection_type
    from app.services.connector_test.scope_check import scope_probe
    from app.services.connector_test_service import CONNECTOR_TESTS
    from app.services.inbound_alerts.change_poller import change_fetchers
    from app.services.knowledge.sources.sync.kinds import KINDS
    from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
    from app.services.mcp_governed_dispatch import GOVERNED_MCP_TOOLS
    from app.services.named_connections.descriptors import DESCRIPTORS
    from app.services.secure_work.intake.registry import source_types
    from app.services.workflow_runs.sources.contract import source_keys
    from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
    from app.tool_contracts.connector_labels import CONNECTOR_LABELS
    from app.tool_contracts.tool_names import ToolName
    from app.tool_definitions import get_all_definitions
    from app.tools.registry import TOOL_REGISTRY

    assert set(ToolName) <= BUILT_IN_TOOL_NAMES

    assert set(registry.providers()) == (set() if mode in ("ci", "issues") else set(keys))
    from app.services.workflow_runs.platform.ci_states import ci_providers

    active = set(registry.providers())
    source = backend / "app" / "connector_packs"
    for component in ("workflow_scm", "workflow_tickets", "work_events", "review_spec",
                      "pull_request_events", "review_bot", "workflow_rules", "work_fields"):
        expected = {key for key in active if (source / key / f"{component}.py").is_file()}
        modules = registry.provider_modules(component)
        assert set(modules) == expected, (component, expected, set(modules))
        for key, module in modules.items():
            assert module.__name__ == f"octryx_provider_{key}.{component}"
    points = {(ext.point, ext.version) for spec in registry.providers().values() for ext in spec.extensions}
    for point, version in points:
        modules = registry.provider_modules(point=point, version=version)
        expected = {key: spec.extension(point, version) for key, spec in registry.providers().items()
                    if spec.extension(point, version)}
        assert {key: module.__name__ for key, module in modules.items()} == {
            key: f"octryx_provider_{key}.{name}" for key, name in expected.items()
        }
    for name in ("github_evidence", "github_issue_cache", "github_issue_reader"):
        path = f"app.services.code_intelligence.{name}"
        assert (find_spec(path) is not None) == ("github" in active)
    expected_ci = {key for key in active
                   if (source / key / "runtime/services/workflow_runs/platform" / f"{key}_ci.py").is_file()}
    assert set(ci_providers()) == expected_ci
    for k, d in DESCRIPTORS.items():
        connection_type(d)
        if d.lists_visible_scopes:
            assert scope_probe(k).__module__ == "octryx_provider_" + k + ".health"
    for module in ("confluence_v2", "confluence_v2_transport", "publication_v2", "publication_recovery", "auto_page_write"):
        path = f"app.services.workflow_runs.documentation.{module}"
        assert (find_spec(path) is not None) == ("confluence" in keys), path
    schema = app.main.app.openapi()
    defs = get_all_definitions()
    assert set(defs) == BUILT_IN_TOOL_NAMES
    if "ci" in registry.providers():
        assert "get_pipeline_logs" in defs
        assert ("trigger_workflow" in defs) == bool({"github", "gitlab"} & set(keys))
        for key in {"github", "gitlab", "azure_devops"} - set(keys):
            assert key not in str(defs["get_pipeline_logs"]).lower()
    if "issues" in registry.providers():
        for key in {"linear", "sonarqube"} - set(keys):
            assert key not in str(defs["list_issues"]).lower()
    for key, tool, client in [
        ("jira", "get_jira_ticket", "app.tools.jira_impl"),
        ("servicenow", "get_servicenow_record", "app.tools.connectors.servicenow"),
        ("confluence", "search_confluence", "app.tools.confluence"),
    ]:
        enabled = key in keys
        assert (key in CONNECTOR_LABELS) == enabled
        assert (find_spec(client) is not None) == enabled, (key, client)
        for catalog in [KINDS, CONNECTOR_TESTS, DESCRIPTORS]:
            assert (key in catalog) == enabled, (key, list(catalog))
        for catalog in [TOOL_REGISTRY, defs, CONNECTOR_MCP_TOOLS]:
            assert (tool in catalog) == enabled, (key, tool)
        if key != "confluence":
            assert (key in source_types()) == enabled
            assert (key in source_keys()) == enabled
            assert (key + "_change" in change_fetchers()) == enabled
        if key == "jira":
            assert ("jira_release_status" in GOVERNED_MCP_TOOLS) == enabled
        if not enabled:
            assert not any(key in path.lower() for path in schema["paths"])
            assert not any(key in name.lower() for name in defs)
    assert set(TOOL_REGISTRY) == set(defs)
    assert not any(
        n.startswith("app.") and any(k in n for k in ["jira", "servicenow", "confluence"] if k not in keys)
        for n in sys.modules
    )
    print("PASS", mode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheels", type=Path)
    parser.add_argument("selection", help="none or comma-separated provider keys")
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[3]
    keys = [] if args.selection == "none" else args.selection.split(",")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for key in keys:
            if not key.isidentifier():
                parser.error("Invalid package key")
            [wheel] = args.wheels.glob(f"octryx_provider_{key}-*.whl")
            with zipfile.ZipFile(wheel) as archive:
                archive.extractall(root)
        sys.path[:0] = [folder, str(backend)]
        verify(backend, root, args.selection, keys)


if __name__ == "__main__":
    main()
