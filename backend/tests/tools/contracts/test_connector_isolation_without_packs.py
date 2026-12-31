"""Without provider packages, no definition of a connector tool is exposed and the core tools stay."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[3]
_PROBE = """
import json
import app.connector_registry as registry
{setup}
import app.main
from app.tool_definitions import get_all_definitions
from app.tool_definitions.classification import GENERIC_CONNECTOR_DEFINITIONS
from app.tool_definitions.connectors import get_connectors_definitions
from app.tools.registry import TOOL_REGISTRY
print("PROBE" + json.dumps({{
    "defined": list(get_all_definitions()), "registered": list(TOOL_REGISTRY),
    "connectors": [*get_connectors_definitions(), *GENERIC_CONNECTOR_DEFINITIONS],
}}))
"""
_ONLY_SERVICENOW = """
candidates = registry._candidates
registry._candidates = lambda: (row for row in candidates() if row[0] == "servicenow")
"""


def _probe(setup: str) -> dict[str, list[str]]:
    done = subprocess.run([sys.executable, "-c", _PROBE.format(setup=setup)], cwd=_BACKEND, capture_output=True,
                          text=True)
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(row for row in done.stdout.splitlines() if row.startswith("PROBE"))
    return json.loads(line.removeprefix("PROBE"))


@pytest.mark.parametrize(("setup", "connectors"), [
    ('registry.PACKS = "absent"', set()),
    (_ONLY_SERVICENOW, {"list_servicenow_incidents"}),
])
def test_only_installed_providers_are_defined(setup: str, connectors: set[str]) -> None:
    found = _probe(setup)
    assert sorted(set(found["defined"]) - set(found["registered"])) == []
    assert set(found["connectors"]) == connectors
    assert "run_kubectl" not in found["defined"]
    assert {"knowledge_retrieve", "read_workspace_file"} <= set(found["defined"])
    assert ("list_servicenow_records" in found["defined"]) is bool(connectors)
