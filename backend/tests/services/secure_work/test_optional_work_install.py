"""A process without Work adapters must still load native Work and the HTTP application."""

import os
from pathlib import Path

from tests.fresh_interpreter_support import run_python_probe

_NATIVE = """
import sys
import app.connector_registry as registry

# An uninstalled provider has neither its manifest nor its implementation.
candidates = registry._candidates
absent = {"jira", "bitbucket", "servicenow", "custom_rest"}
registry._candidates = lambda: (row for row in candidates() if row[0] not in absent)
for name in ("jira", "servicenow", "custom_rest"):
    sys.modules["app.services.secure_work." + name] = None

for module in ("app.tools.jira_impl", "app.tools.bitbucket_impl", "app.tools.connectors.servicenow"):
    sys.modules[module] = None

import app.main
from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
from app.tools.registry import TOOL_REGISTRY
for tools in (CONNECTOR_MCP_TOOLS, TOOL_REGISTRY):
    assert not {"get_jira_ticket", "get_servicenow_record", "list_bitbucket_repositories"}.intersection(tools)
from app.services.secure_work import list_work_items, transition_work_item
from app.services.secure_work.intake.registry import source_types

assert not set(source_types()).intersection({"jira", "servicenow", "custom_rest"})
assert callable(list_work_items) and callable(transition_work_item)
"""


def test_native_installation_imports_the_http_application(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/native.db"}
    result = run_python_probe(_NATIVE, cwd=Path(__file__).resolve().parents[3], env=env)
    assert result.returncode == 0, result.stderr


_EXTENSION = """
from app.services.secure_work.intake.registry import GENERIC_SYNC_TASK_TYPE, SourceEntry

ENTRY = SourceEntry("sample_tracker", "Sample tracker", GENERIC_SYNC_TASK_TYPE, "sample_provider:SOURCE")

class Provider:
    source_type = ENTRY.source_type
    label = ENTRY.label
    connector = key_field = None
    what_keys = ()
    analyzes_after_sync = False

    def scope_key(self, item):
        return item.source_key

    def unexpected(self, *args, **kwargs):
        raise AssertionError("Registration must not contact a provider")

    wants_auto_analysis = draft_what = save = discover = count = unexpected
    require_connection = preview = sync = reschedule = run_scheduled = unexpected

SOURCE = Provider()
"""

_DISCOVER = """
import os, sys
from types import SimpleNamespace
sys.path.insert(0, os.environ["SAMPLE_SITE"])
from app.services.secure_work.intake.registry import require_source, source_types
from app.services.secure_work.source_write_back import write_back_of

assert "sample_tracker" in source_types()
assert require_source("sample_tracker").scope_key(SimpleNamespace(source_key="A")) == "A"
assert write_back_of("sample_tracker") is None
"""


def test_installed_package_contributes_through_python_metadata_only(tmp_path):
    info = tmp_path / "sample_provider-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: sample-provider\nVersion: 1\n")
    (info / "entry_points.txt").write_text("[octryx.work_sources]\nsample_tracker = sample_provider:ENTRY\n")
    (tmp_path / "sample_provider.py").write_text(_EXTENSION)
    env = {**os.environ, "SAMPLE_SITE": str(tmp_path), "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/test.db"}
    result = run_python_probe(_DISCOVER, cwd=Path(__file__).resolve().parents[3], env=env)
    assert result.returncode == 0, result.stderr
