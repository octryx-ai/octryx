"""The identity packages depend in one direction: service -> corp_identity -> office_identity -> office_open_xml."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import app.services
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

SERVICE = "app.services.corp_identity_service"
CORP = "app.services.corp_identity"
OFFICE = "app.services.office_identity"
OPEN_XML = "app.services.office_open_xml"
HYGIENE = "app.services.disk_hygiene"
BACKEND = Path(next(iter(app.services.__path__))).parents[1]


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    prefixes = tuple(name.replace(".", "/") for name in (SERVICE, CORP, OFFICE, OPEN_XML, HYGIENE))
    index = index_sources({path: text for path, text in app_sources().items()
                           if path.startswith(tuple(f"{prefix}{end}" for prefix in prefixes for end in ("/", ".py")))})
    edges: dict[str, set[str]] = {}
    for module in index.app_modules:
        # Imports inside functions count: a deferred import hides a cycle, it does not remove one.
        targets = {package_of(target) for target in import_edges(index, module, module_level_only=False)}
        edges.setdefault(package_of(module), set()).update(targets - {package_of(module)})
    return edges


def test_the_identity_packages_and_disk_hygiene_form_no_cycle(graph):
    assert {SERVICE, CORP, OFFICE, OPEN_XML, HYGIENE} <= set(graph)
    assert cycles(graph) == []


@pytest.mark.parametrize(("source", "allowed"), [
    (OPEN_XML, set()),
    (OFFICE, {OPEN_XML}),
    (CORP, {OFFICE, OPEN_XML}),
    (SERVICE, {CORP}),
])
def test_each_identity_package_only_reaches_down(graph, source, allowed):
    assert graph[source] <= allowed


def test_the_open_xml_package_loads_no_other_service():
    code = (
        "import sys\n"
        "import app.services\n"
        "before = set(sys.modules)\n"
        "import app.services.office_open_xml.slide_icons\n"
        "loaded = {name for name in set(sys.modules) - before if name.startswith('app.')}\n"
        f"print(sorted(name for name in loaded if not name.startswith({OPEN_XML!r})))\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "[]"
