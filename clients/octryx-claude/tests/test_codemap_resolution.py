"""How the code map resolves imports, calls, FastAPI routes with their auth, and the tests that reach a symbol."""

from __future__ import annotations

import pytest

from octryx_claude.codemap import build_map
from octryx_claude.codemap.python.modules import module_names
from tests.codemap_support import auth, by_id, calls_from, fixture_copy, route, write

UNMOUNTED = {"kind": "unknown", "unknown": "not reached from an app in the map", "via": "mount"}


@pytest.fixture(scope="module")
def fixture_map(tmp_path_factory) -> dict:
    return build_map(fixture_copy(tmp_path_factory.mktemp("codemap")))


def _call(code_map: dict, caller: str, text: str) -> dict:
    return next(call for call in calls_from(code_map, caller) if call["text"] == text)


def _import(code_map: dict, file: str, text: str) -> dict:
    return next(item for item in code_map["imports"] if item["file"] == file and item["text"] == text)


def test_calls_resolve_through_imports_module_aliases_and_the_class(fixture_map):
    resolved = {(call["caller"], call["text"]): call["callee"] for call in fixture_map["calls"]
                if call["resolution"] == "resolved"}
    assert resolved[("app/routers/items.py#add_item", "create_item")] == "app/services/items.py#create_item"
    assert resolved[("app/routers/items.py#read_item", "item_service.get_item")] == "app/services/items.py#get_item"
    assert resolved[("app/routers/admin.py#clear_cache", "app.services.items.reset")] == "app/services/items.py#reset"
    assert resolved[("app/text.py#slugify", "normalize_name")] == "app/text.py#normalize_name"
    validate = "app/services/items.py#ItemStore._validate"
    assert resolved[("app/services/items.py#ItemStore.save", "self._validate")] == validate
    assert resolved[("app/services/items.py#AuditedStore.save", "self._validate")] == validate


def test_a_name_match_is_marked_as_one_and_several_candidates_are_all_listed(fixture_map):
    single = _call(fixture_map, "app/services/items.py#create_item", "normalize_name")
    assert single["resolution"] == "name_only" and single["callee"] == "app/text.py#normalize_name"
    several = _call(fixture_map, "app/services/items.py#create_item", "slugify")
    assert several["resolution"] == "ambiguous" and several["callee"] is None
    assert several["candidates"] == ["app/legacy_text.py#slugify", "app/text.py#slugify"]


def test_calls_to_builtins_locals_unknown_receivers_and_outside_code_are_not_edges(fixture_map):
    texts = {call["text"] for call in fixture_map["calls"]}
    assert not texts & {"len", "ITEMS.get", "ITEMS.clear", "requests.get", "fallback_name", "self.saved.append",
                        "store.save", "self.assertEqual", "HTTPException"}
    assert calls_from(fixture_map, "app/services/items.py#remote_name") == []


def test_imports_resolve_to_files_and_symbols_or_stay_unresolved_with_their_text(fixture_map):
    relative = _import(fixture_map, "app/routers/items.py", "from ..services.items import create_item")
    assert relative["target"] == "app/services/items.py" and relative["symbol"] == "app/services/items.py#create_item"
    module = _import(fixture_map, "app/routers/items.py", "from ..services import items as item_service")
    assert module["resolution"] == "resolved" and module["symbol"] is None
    reexport = _import(fixture_map, "app/main.py", "from app.routers import api_router")
    assert reexport["target"] == "app/routers/api.py"
    missing = _import(fixture_map, "app/services/items.py", "from app.missing import fallback_name")
    assert missing["resolution"] == "unresolved" and missing["reason"] == "not_in_repo" and missing["target"] is None
    assert _import(fixture_map, "app/routers/admin.py", "from vendor_auth import vendor_guard")["resolution"] \
        == "unresolved"


def test_a_name_bound_by_an_unresolvable_import_is_never_matched_by_name(tmp_path):
    write(tmp_path, "pkg/helpers.py", "def helper() -> int:\n    return 1\n")
    write(tmp_path, "top.py", "from ...outside import helper\n\n\ndef run() -> int:\n    return helper()\n")
    code_map = build_map(tmp_path)
    assert _import(code_map, "top.py", "from ...outside import helper")["reason"] == "beyond_root"
    assert calls_from(code_map, "top.py#run") == []


def test_module_names_follow_packages_namespace_portions_and_src_layouts():
    names = module_names(["src/pkg/__init__.py", "src/pkg/mod.py", "src/pkg/plain/deep.py", "tests/test_a.py",
                          "app/__init__.py", "app/routers/x.py"], "repo")
    assert names == {"src/pkg/__init__.py": "pkg", "src/pkg/mod.py": "pkg.mod", "src/pkg/plain/deep.py":
                     "pkg.plain.deep", "tests/test_a.py": "test_a", "app/__init__.py": "app",
                     "app/routers/x.py": "app.routers.x"}
    assert module_names(["__init__.py", "services/x.py"], "app") == {"__init__.py": "app", "services/x.py":
                                                                     "app.services.x"}


def test_routes_join_the_prefixes_of_every_include_and_router(fixture_map):
    paths = sorted((item["method"], item["path"], item["mounted"]) for item in fixture_map["routes"])
    assert paths == [("DELETE", "/api/v1/ops/admin/cache", True), ("GET", "/api/v1/items/{item_id}", True),
                     ("GET", "/api/v1/ops/admin/audit", True), ("GET", "/health", True),
                     ("GET", "/orphan/ping", False), ("POST", "/api/v1/items/", True)]
    read = route(fixture_map, "GET", "/api/v1/items/{item_id}")
    assert read["mount"] == "app/main.py#app > app/routers/api.py#api_router > app/routers/items.py#router"
    assert read["handler"] == "app/routers/items.py#read_item" and read["app"] == "app/main.py#app"
    orphan = route(fixture_map, "GET", "/orphan/ping")
    assert orphan["app"] is None and orphan["router"] == "app/routers/orphan.py#router"
    assert orphan["mount"] == "app/routers/orphan.py#router" and orphan["path_known"] is False


def test_route_auth_lists_every_guard_and_names_an_unresolvable_one_unknown(fixture_map):
    assert sorted(auth(route(fixture_map, "GET", "/api/v1/items/{item_id}"))) == [
        ("app", "app/security.py#audit_request"), ("include", "app/security.py#require_user"),
        ("parameter", "app/security.py#scoped_token"), ("router", "app/security.py#require_user")]
    assert ("decorator", "app/security.py#require_admin") in auth(route(fixture_map, "POST", "/api/v1/items/"))
    assert ("decorator", "unknown:Depends(make_guard('ops'))") in auth(
        route(fixture_map, "DELETE", "/api/v1/ops/admin/cache"))
    assert ("parameter", "unknown:Depends(vendor_guard)") in auth(route(fixture_map, "GET", "/api/v1/ops/admin/audit"))
    assert route(fixture_map, "GET", "/orphan/ping")["auth"] == [UNMOUNTED]
    assert all(UNMOUNTED not in item["auth"] for item in fixture_map["routes"] if item["mounted"])
    kinds = {entry["kind"] for entry in route(fixture_map, "GET", "/api/v1/items/{item_id}")["auth"]}
    assert kinds == {"depends", "security"}


def test_an_include_into_an_unresolvable_app_keeps_the_known_part_of_the_chain_and_says_so(tmp_path):
    write(tmp_path, "svc/__init__.py", "")
    write(tmp_path, "svc/guards.py", "def staff() -> None:\n    return None\n")
    write(tmp_path, "svc/routes.py", "from fastapi import APIRouter\n\nrouter = APIRouter(prefix=PREFIX)\n\n\n"
                                     "@router.get('/x', dependencies=GUARDS)\ndef handler() -> int:\n    return 1\n")
    write(tmp_path, "svc/parent.py", "from fastapi import APIRouter, Depends\n\nfrom .guards import staff\n"
                                     "from .routes import router\n\nparent = APIRouter(prefix='/staff', "
                                     "dependencies=[Depends(staff)])\nparent.include_router(router)\n")
    write(tmp_path, "svc/setup.py", "from .parent import parent\n\n\ndef configure(app) -> None:\n"
                                    "    app.include_router(wrap(parent), prefix='/v2')\n")
    code_map = build_map(tmp_path)
    outside = next(item for item in code_map["router_includes"] if item["file"] == "svc/setup.py")
    assert outside["parent"] is None and outside["parent_text"] == "app" and outside["router"] is None
    found = code_map["routes"][0]
    assert found["mounted"] is False and found["app"] is None and found["path_known"] is False
    assert found["path"] == "/staff<PREFIX>/x" and found["mount"] == "svc/parent.py#parent > svc/routes.py#router"
    assert found["auth"] == [{"kind": "depends", "symbol": "svc/guards.py#staff", "via": "router"},
                             {"kind": "expression", "unknown": "GUARDS", "via": "decorator"}, UNMOUNTED]


def test_a_known_include_prefix_into_an_unresolvable_app_is_kept(tmp_path):
    write(tmp_path, "api.py", "from fastapi import APIRouter, Depends\n\nfrom guards import staff\n\n"
                              "router = APIRouter(prefix='/r')\n\n\n@router.get('/x')\ndef handler() -> int:\n"
                              "    return 1\n\n\ndef configure(app) -> None:\n"
                              "    app.include_router(router, prefix='/v2', dependencies=[Depends(staff)])\n")
    write(tmp_path, "guards.py", "def staff() -> None:\n    return None\n")
    found = build_map(tmp_path)["routes"][0]
    assert found["path"] == "/v2/r/x" and found["path_known"] is False
    assert found["auth"] == [{"kind": "depends", "symbol": "guards.py#staff", "via": "include"}, UNMOUNTED]


def test_pytest_and_unittest_tests_reach_symbols_directly_and_through_helpers_and_fixtures(fixture_map):
    tests = by_id(fixture_map["tests"])
    assert {key: value["framework"] for key, value in tests.items()} == {
        "tests/test_admin.py::AdminTest::test_clear_cache": "unittest",
        "tests/test_items.py::TestReset::test_reset": "pytest",
        "tests/test_items.py::test_create_and_read": "pytest", "tests/test_items.py::test_store_saves": "pytest"}
    edges = {(edge["test"].rpartition("::")[2], edge["symbol"]): edge.get("through", [])
             for edge in fixture_map["test_edges"]}
    assert edges == {
        ("test_clear_cache", "app/routers/admin.py#clear_cache"): [],
        ("test_reset", "app/services/items.py#reset"): [],
        ("test_reset", "app/services/items.py#get_item"): [],
        ("test_create_and_read", "app/services/items.py#get_item"): [],
        ("test_create_and_read", "app/services/items.py#create_item"): ["tests/test_items.py#_make"],
        ("test_store_saves", "app/services/items.py#ItemStore"): ["tests/conftest.py#store"]}
    assert {edge["source"] for edge in fixture_map["test_edges"]} == {"static"}


def test_symbols_carry_kind_visibility_and_route_handlers(fixture_map):
    symbols = by_id(fixture_map["symbols"])
    assert symbols["app/routers/items.py#read_item"]["kind"] == "route_handler"
    assert symbols["app/services/items.py#ItemStore.save"]["kind"] == "method"
    assert symbols["app/services/items.py#ItemStore._validate"]["exported"] is False
    assert symbols["app/services/items.py#AuditedStore"]["bases"] == "ItemStore"
    assert symbols["tests/conftest.py#store"]["decorators"] == ["pytest.fixture"]
    assert "app/security.py#make_guard.guard" not in symbols


def test_a_repeated_definition_gets_its_own_stable_id(tmp_path):
    write(tmp_path, "twice.py", "class Box:\n    @property\n    def size(self) -> int:\n        return 1\n\n"
                                "    @size.setter\n    def size(self, value: int) -> None:\n"
                                "        self.value = value\n")
    symbols = by_id(build_map(tmp_path)["symbols"])
    assert symbols["twice.py#Box.size"]["line"] == 3 and symbols["twice.py#Box.size@2"]["line"] == 7


def test_a_method_follows_the_c3_order_and_an_unresolved_earlier_base_makes_it_ambiguous(tmp_path):
    write(tmp_path, "base.py", "class Local:\n    def m(self) -> int:\n        return 1\n\n\n"
                               "class A:\n    def m(self) -> int:\n        return 1\n\n\nclass B(A):\n    pass\n\n\n"
                               "class C(A):\n    def m(self) -> int:\n        return 2\n")
    write(tmp_path, "use.py", "from base import B, C, Local\nfrom vendor import External\n\n\n"
                              "class First(External, Local):\n    def run(self) -> int:\n        return self.m()\n\n\n"
                              "class Second(Local, External):\n    def run(self) -> int:\n        return self.m()\n\n\n"
                              "class Diamond(B, C):\n    def run(self) -> int:\n        return self.m()\n\n\n"
                              "class Generic(Unknown[int], Local):\n    def run(self) -> int:\n"
                              "        return self.m()\n")
    code_map = build_map(tmp_path)
    first = _call(code_map, "use.py#First.run", "self.m")
    assert first["resolution"] == "ambiguous" and first["candidates"] == ["base.py#Local.m"]
    assert _call(code_map, "use.py#Second.run", "self.m")["callee"] == "base.py#Local.m"
    assert _call(code_map, "use.py#Diamond.run", "self.m")["callee"] == "base.py#C.m"
    assert _call(code_map, "use.py#Generic.run", "self.m")["resolution"] == "ambiguous"


def test_a_call_through_a_module_name_two_files_share_is_ambiguous_with_both(tmp_path):
    write(tmp_path, "one/util.py", "def helper() -> int:\n    return 1\n")
    write(tmp_path, "two/util.py", "def helper() -> int:\n    return 2\n")
    write(tmp_path, "main.py", "import util\n\n\ndef run() -> int:\n    return util.helper()\n")
    code_map = build_map(tmp_path)
    call = _call(code_map, "main.py#run", "util.helper")
    assert call["resolution"] == "ambiguous" and call["callee"] is None
    assert call["candidates"] == ["one/util.py#helper", "two/util.py#helper"]
    assert _import(code_map, "main.py", "import util")["reason"] == "ambiguous_module"


def test_a_package_inside_an_outer_package_resolves_by_the_name_its_imports_use(tmp_path):
    write(tmp_path, "__init__.py", "")
    write(tmp_path, "app/__init__.py", "")
    write(tmp_path, "app/models/__init__.py", "class Item:\n    pass\n")
    write(tmp_path, "app/services/__init__.py", "")
    write(tmp_path, "app/services/items.py",
          "from app.models import Item\n\n\ndef make() -> Item:\n    return Item()\n")
    write(tmp_path, "tests/__init__.py", "")
    write(tmp_path, "tests/helpers.py", "from app.services.items import make\n\n\ndef built():\n    return make()\n")
    write(tmp_path, "tests/test_items.py",
          "from tests.helpers import built\nimport json\n\n\ndef test_make():\n    assert built()\n")
    code_map = build_map(tmp_path)
    assert _import(code_map, "app/services/items.py", "from app.models import Item")["symbol"] == \
        "app/models/__init__.py#Item"
    assert _import(code_map, "tests/helpers.py", "from app.services.items import make")["resolution"] == "resolved"
    assert _import(code_map, "tests/test_items.py", "import json")["reason"] == "not_in_repo"
    assert _call(code_map, "app/services/items.py#make", "Item")["callee"] == "app/models/__init__.py#Item"
    edges = {(edge["test"], edge["symbol"]) for edge in code_map["test_edges"]}
    assert ("tests/test_items.py::test_make", "app/services/items.py#make") in edges


def test_only_a_package_right_inside_the_outer_one_gets_its_short_name_and_a_known_name_keeps_its_meaning(tmp_path):
    for folder in ("pkg", "pkg/app", "pkg/app/types", "pkg/web"):
        write(tmp_path, f"{folder}/__init__.py", "")
    write(tmp_path, "pkg/app/util.py", "def helper() -> int:\n    return 1\n")
    write(tmp_path, "pkg/web/tools.py", "def helper() -> int:\n    return 1\n")
    write(tmp_path, "pkg/app/types/names.py", "VALUE = 1\n")
    write(tmp_path, "util.py", "def helper() -> int:\n    return 2\n")
    write(tmp_path, "main.py", "import util\nimport web.tools\nimport types\nfrom names import VALUE\n\n\n"
          "def run() -> int:\n    return util.helper() + web.tools.helper()\n")
    code_map = build_map(tmp_path)
    assert _call(code_map, "main.py#run", "util.helper")["callee"] == "util.py#helper"
    assert _call(code_map, "main.py#run", "web.tools.helper")["callee"] == "pkg/web/tools.py#helper"
    assert _import(code_map, "main.py", "import types")["reason"] == "not_in_repo"
    assert _import(code_map, "main.py", "from names import VALUE")["reason"] == "not_in_repo"
