"""Private modules and symbols stay private however the import is spelled."""

import pytest

from tests.guards._dynamic_loaders import COMPUTED_IMPORT, FILE_LOADER, detected_sites
from tests.guards._import_graph import index_sources, reachable
from tests.guards.module_boundaries import python_edges

LAYOUT = {
    "app/services/a/__init__.py": "",
    "app/services/b/__init__.py": "",
    "app/services/b/api.py": "",
    "app/services/b/_other.py": "",
    "app/tools/__init__.py": "",
    "app/tools/diagram.py": "",
    "app/tools/code_impl/__init__.py": "",
    "app/tools/code_impl/_edit.py": "",
    "app/tools/runtime_impl/__init__.py": "",
    "app/tools/runtime_impl/_policy.py": "",
    "app/tools/registry_impl/__init__.py": "",
}


def _private(path: str, source: str) -> set[str]:
    _, private = python_edges(index_sources({**LAYOUT, path: source}))
    return {item.partition(" -> ")[2] for item in private}


@pytest.mark.parametrize("source", [
    "from importlib import import_module as load\nload('app.services.b._other')",
    "from importlib import import_module as load\nload(name='app.services.b._other')",
    "import importlib as lib\nload = lib.import_module\nload('app.services.b._other')",
    "import importlib\nimportlib.import_module('._other', package='app.services.b')",
    "import builtins as b\nb.__import__(name='app.services.b._other')",
    "load = __import__\nload('app.services.b', fromlist=['_other'])",
])
def test_a_loader_alias_or_keyword_is_an_edge(source):
    graph, _ = python_edges(index_sources({**LAYOUT, "app/services/a/mod.py": source}))
    assert graph["app.services.a"] == {"app.services.b"}
    assert _private("app/services/a/mod.py", source) == {"app.services.b._other"}


def test_a_loader_alias_counts_for_reachability_and_computed_sites():
    alias = "from importlib import import_module as load\n"
    index = index_sources({"app/main.py": alias + "load(name='app.lazy')", "app/lazy.py": ""})
    assert "app.lazy" in reachable(index, ["app.main"], {})
    assert detected_sites(index) == set()
    index = index_sources({"app/main.py": alias + "from importlib.util import spec_from_file_location as spec\n"
                                                  "def run(name):\n    load(name)\n    spec(name, name)\n"})
    assert detected_sites(index) == {("app.main", COMPUTED_IMPORT), ("app.main", FILE_LOADER)}


@pytest.mark.parametrize("source", [
    "from app.services.b import api\napi._read()",
    "from ..b import api as other\ndef run():\n    return other._read",
    "import app.services.b.api\napp.services.b.api._read()",
    "import app.services.b.api as api\nalias = api\nalias._read()",
    "import app.services.b as b\nb.api._read()",
    "from app.services.b import api\ngetattr(api, '_read')()",
    "import importlib\nimportlib.import_module('app.services.b.api')._read()",
    "import importlib\nmod = importlib.import_module(name='app.services.b.api')\nmod._read()",
])
def test_a_private_attribute_of_an_imported_module_is_reported(source):
    assert _private("app/services/a/mod.py", source) == {"app.services.b.api._read"}


@pytest.mark.parametrize("source", [
    "from app.services.b import api\napi.__name__",
    "from app.services.b import api\ndef run(api):\n    return api._read",
    "from app.services.b import api\ndef run():\n    api = make()\n    return api._read",
    "from app.services.b import api\n[api._read for api in rows]",
    "from app.services.b.api import Client\nClient._read",
    "from app.services.a import own\nown._read",
])
def test_shadowed_names_objects_and_own_modules_are_not_reported(source):
    index_extra = {"app/services/a/own.py": ""}
    _, private = python_edges(index_sources({**LAYOUT, **index_extra, "app/services/a/mod.py": source}))
    assert private == set()


@pytest.mark.parametrize(("source", "target"), [
    ("from octryx_example.engine import _run", "octryx_example.engine._run"),
    ("from octryx_example import _engine", "octryx_example._engine"),
    ("from octryx_example._engine import run", "octryx_example._engine.run"),
    ("import octryx_example._engine", "octryx_example._engine"),
    ("from octryx_example import engine as e\ne._run()", "octryx_example.engine._run"),
    ("import importlib\nimportlib.import_module(name='octryx_example._engine')", "octryx_example._engine"),
])
def test_the_host_cannot_use_private_sdk_names(source, target):
    assert _private("app/services/a/mod.py", source) == {target}


def test_the_host_can_use_the_public_sdk():
    assert _private("app/services/a/mod.py", "from octryx_example import WAIT as _WAIT, __version__\n_WAIT.run()") == set()


@pytest.mark.parametrize(("path", "source", "expected"), [
    ("app/tools/code_impl/_x.py", "from app.tools.runtime_impl._policy import check",
     {"app.tools.runtime_impl._policy"}),
    ("app/tools/code_impl/_x.py", "from ..diagram import _wrap", {"app.tools.diagram._wrap"}),
    ("app/tools/other.py", "from app.tools.code_impl import _edit",
     {"app.tools.code_impl._edit"}),
    ("app/tools/registry_impl/_x.py", "from app.tools.code_impl._edit import _secret",
     {"app.tools.code_impl._edit._secret"}),
    ("app/tools/registry_impl/_x.py", "from app.tools.code_impl import _edit\n_edit._secret",
     {"app.tools.code_impl._edit._secret"}),
    ("app/tools/registry_impl/_x.py", "from app.tools.code_impl._edit import EditTool", set()),
    ("app/tools/code.py", "from app.tools.code_impl._edit import EditTool", set()),
    ("app/tools/code.py", "from app.tools.diagram import _wrap", set()),
    ("app/tools/code_impl/_x.py", "from ._edit import _helper", set()),
])
def test_tools_subpackages_keep_their_private_modules(path, source, expected):
    index = index_sources({**LAYOUT, path: source})
    graph, _ = python_edges(index)
    assert _private(path, source) == expected
    assert graph["app.tools"] == set()
