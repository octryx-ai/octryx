from tests.guards._import_graph import index_sources
from tests.guards.module_boundaries import graph_debt, python_edges, regressions


def test_lazy_reverse_edge_inside_an_existing_cycle_fails():
    graph = {"a": {"b"}, "b": {"c"}, "c": {"a"}}
    before = graph_debt(graph)
    graph["b"].add("a")
    assert regressions(graph_debt(graph), before) == ["new: cycle b -> a"]


def test_aliases_and_dynamic_imports_cannot_hide_a_private_dependency():
    index = index_sources({
        "app/services/a/mod.py": "def load():\n    from ..b.api import _read as read\n"
                                 "    importlib.import_module('app.services.b._other')\n",
        "app/services/b/api.py": "",
        "app/services/b/_other.py": "",
    })
    graph, private = python_edges(index)
    assert graph["app.services.a"] == {"app.services.b"}
    assert private == {"private app.services.a.mod -> app.services.b.api._read",
                       "private app.services.a.mod -> app.services.b._other"}


def test_old_dependency_cannot_be_traded_for_another():
    assert regressions({"private x -> y"}, {"private x -> z"}) == ["new: private x -> y", "remove: private x -> z"]
    assert graph_debt({"a": {"b"}}) == set()


def test_review_cannot_hide_new_violations_by_regenerating_the_inventory():
    from tests.guards.module_boundaries import expanded_exceptions

    old = {"web file a.ts 312", "web function a.ts view#1 66", "python cycle x -> y"}
    assert expanded_exceptions({"web file a.ts 301", "web function a.ts view#1 65"}, old) == []
    assert expanded_exceptions({"web file a.ts 313", "python cycle y -> x"}, old) == [
        "python cycle y -> x", "web file a.ts 313",
    ]
