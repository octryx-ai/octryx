"""Connector policies are shared by adapters and usable without a web server."""

import ast
import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

APP = Path(__file__).resolve().parents[3] / "app"


def test_catalog_runs_without_web_and_callers_cannot_mutate_the_presets():
    subprocess.run([sys.executable, "-c", """
import sys
from app.services.mcp_server_catalog import server_catalog
assert not any(name == "app.web" or name.startswith("app.web.") for name in sys.modules)
catalog = server_catalog()
assert catalog and all(key == item["slug"] for key, item in catalog.items())
first = next(iter(catalog))
catalog[first]["name"] = "changed"
assert server_catalog()[first]["name"] != "changed"
"""], cwd=APP.parent, check=True)


def _import_targets(source: str, package: str) -> set[str]:
    targets = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            targets |= {item.name for item in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parents = package.split(".")
                base = ".".join([*parents[:len(parents) - node.level + 1], *([base] if base else [])])
            targets |= {f"{base}.{item.name}" for item in node.names}
    return targets


def _forbidden(target: str, *, service: bool) -> bool:
    if "web._helpers.context_runtime" in target or target.endswith("._MCP_CATALOG"):
        return True
    if not service:
        return False
    private_tool = target.startswith("app.tools.") and any(part.startswith("_") for part in target.split("."))
    return private_tool or target.endswith("._run_governed_tool_checks")


@pytest.mark.parametrize("where", ["services/knowledge/sources/sync", "services/workflow_runs/documentation",
                                   "services/workflow_runs/sources", "services/secure_work/jira",
                                   "services/jira_connector", "services/confluence_connector",
                                   "services/admin/panel", "tools"])
def test_consumers_do_not_import_private_connector_or_web_helpers(where):
    paths = sorted((APP / where).rglob("*.py"))
    paths.extend(APP.glob(f"connector_packs/*/runtime/{where}/**/*.py"))
    assert paths, "the checked directory exists"
    imports = []
    for path in paths:
        parts = path.parent.relative_to(APP).parts
        package = ".".join(("app", *(parts[3:] if parts[0] == "connector_packs" else parts)))
        imports += [(path.name, target) for target in _import_targets(path.read_text(), package)
                    if _forbidden(target, service=where.startswith("services/"))]
    assert not imports


@pytest.mark.parametrize("source", [
    "import app.tools.jira_impl._jira_errors",
    "import app.tools.jira_impl._jira_errors as errors",
    "from app.tools import _confluence_access",
    "from app.tools.jira_impl import _jira_errors as errors",
    "from app.tools.jira_impl._jira_errors import jql_error_message",
    "from ....tools.jira_impl._jira_errors import jql_error_message",
    "def late():\n    from ....tools import _confluence_access",
])
def test_no_import_form_hides_a_private_tool_dependency(source):
    assert any(_forbidden(target, service=True) for target in _import_targets(source, "app.services.secure_work.jira"))


def test_public_tool_imports_stay_allowed():
    source = "from ....tools.registry import execute_tool_with_plugins\nfrom ._own import helper"
    assert not any(_forbidden(target, service=True)
                   for target in _import_targets(source, "app.services.workflow_runs.sources"))


@pytest.mark.parametrize("module", [
    "app.tools.jira_impl._jira_allowlist", "app.tools.jira_impl._jira_api_versions",
    "app.tools.jira_impl._jira_cloud", "app.tools.jira_impl._jira_errors",
    "app.tools._confluence_instance", "app.tools._confluence_storage",
    "app.services.confluence_pages.rules", "app.services.secure_work.custom_rest.listing",
])
def test_a_connector_contract_has_no_second_import_path(module):
    assert importlib.util.find_spec(module) is None


def test_the_connection_test_reads_jira_versions_without_the_tool_layer():
    source = (APP / "connector_packs/jira/health.py").read_text()
    assert not [target for target in _import_targets(source, "app.connector_packs.jira")
                if target.startswith("app.tools.")]


def test_the_public_jira_modules_import_only_modules_that_exist():
    for path in (APP / "services/jira_connector").glob("*.py"):
        for target in _import_targets(path.read_text(), "app.services.jira_connector"):
            if target.startswith("app."):
                assert importlib.util.find_spec(target.rpartition(".")[0]), target
                module = importlib.import_module(target.rpartition(".")[0])
                assert hasattr(module, target.rpartition(".")[2]), f"{path.name}: {target}"


def test_tools_and_services_share_the_public_jira_functions():
    from app.connector_packs.jira import health as jira_health
    from app.services.jira_connector import api_versions, errors, projects
    from app.services.secure_work.jira import jira_connector
    from app.tools.jira_impl import _jira_helpers_api, _jira_helpers_context, _jira_query_search

    for consumer in (jira_connector, _jira_helpers_api, jira_health):
        assert consumer.api_versions is api_versions.api_versions
        assert consumer.remember_api_version is api_versions.remember_api_version
    assert jira_connector.jql_error_message is _jira_query_search.jql_error_message is errors.jql_error_message
    assert _jira_helpers_context.allowed_projects_of is projects.allowed_projects_of


def test_issue_and_project_rules_are_the_same_at_both_entry_points():
    from app.services.jira_connector import issue_scope, jql
    from app.services.knowledge.sources.sync import jira
    from app.tools.jira_impl import _jira_helpers_jql, _jira_query_ticket_actions

    assert (jira.issue_in_allowlist is _jira_query_ticket_actions.issue_in_allowlist
            is issue_scope.issue_in_allowlist)
    for body in ('summary ~ "a or b"', 'status = "new" OR status = "open"'):
        expected = jql.confine_jql(body, jql.project_clause(("TEST",)))
        assert jira.build_jql(("TEST",), body) == expected + " ORDER BY created ASC, key ASC"
        assert _jira_helpers_jql._inject_project_restriction(body, ["TEST"]) == expected


def test_confluence_target_uses_the_tool_policy_with_the_same_instance_pin():
    from app.services.confluence_connector import access, instance
    from app.services.workflow_runs.documentation import target
    from app.tools import _confluence_access, confluence

    assert target.adapter().instance is confluence.confluence_instance is instance.confluence_instance
    for enabled in (True, False):
        config = {"confluence_allowed_spaces": [{"key": "TEST", "enabled": enabled}]}
        assert target._space_allowed(config, "test") is enabled
        assert access.space_allowed(config, "test") is enabled
        assert _confluence_access.space_allowed(SimpleNamespace(project_config=config), "test") is enabled


def test_workflow_and_registry_use_one_governance_gate():
    from app.runtime_lifecycle import get_platform_runtime
    from app.tools import registry, registry_governance

    assert get_platform_runtime().workflow_actions.governance is registry_governance
    assert registry._run_governed_tool_checks is registry_governance.run_governed_tool_checks
