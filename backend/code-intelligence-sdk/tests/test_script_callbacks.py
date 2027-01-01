"""Member callbacks own the calls in their bodies. Assignment does not execute a callback."""

import unittest

from octryx_code_intelligence import Snapshot


def _calls(source: str, suffix: str = "ts") -> list[tuple[str, str, int]]:
    files = {"actions.ts": "export function apply() {}\n", f"entry.{suffix}": source}
    data = Snapshot.from_files("client", "head", files).as_dict()
    names = {node["id"]: node["name"] for node in data["nodes"] if "name" in node}
    return [
        (names[edge["source_node_id"]], names[edge["target_node_id"]], edge["line"])
        for edge in data["edges"]
        if edge["relation"] == "calls"
    ]


class ScriptCallbacks(unittest.TestCase):
    def test_async_member_is_a_dependency_without_calling_it_at_registration(self):
        source = """async function apply(value: string) {}
function install(
  object: Target,
  value: string,
) {
  object.done = async () => {
    await apply(value);
  };
}
"""
        self.assertEqual(_calls(source), [("object.done", "apply", 7)])

    def test_nested_deferred_call_does_not_consume_following_statements(self):
        source = """import { apply } from "./actions";
function install(target) {
  target.done = async () => {
    list.forEach(item => apply(item));
    queue(() => { apply(); });
    await apply();
  };
}
"""
        self.assertEqual(_calls(source), [("target.done", "apply", 6)])

    def test_nested_definition_does_not_consume_following_statements(self):
        for nested in (
            "list.forEach(function (item) { apply(item); });",
            "list.forEach(async function* named(item) { apply(item); });",
            "function local(item: { id: string }): { id: string } { apply(); return item; }",
            "function local(): () => { id: string } { apply(); }",
            "class Local { run() { apply(); } }",
            "const Local = class extends Base<{ id: string }> { run() { apply(); } };",
            "const kind = { class: 'a', function: 'b' };",
            "node.class = value;",
        ):
            with self.subTest(nested=nested):
                source = f"""import {{ apply }} from "./actions";
function install(target) {{
  target.done = async () => {{
    {nested}
    await apply();
  }};
}}
"""
                # A named definition is a symbol of its own and keeps its call.
                calls = [call for call in _calls(source) if call[0] == "target.done"]
                self.assertEqual(calls, [("target.done", "apply", 5)])

    def test_calls_in_a_catch_block_and_after_it_are_kept(self):
        # The graph keeps the first call between two symbols, so each place is tested on its own.
        for handler, line in (("apply(error);", 6), ("other(error);", 9)):
            with self.subTest(handler=handler):
                source = f"""import {{ apply }} from "./actions";
function install(target) {{
  target.done = async () => {{
    try {{ load(); }} catch (error) {{
      try {{ load(); }} catch (apply) {{ apply(); }}
      {handler}
    }}
    load().catch(function (error) {{ apply(error); }});
    apply();
  }};
}}
"""
                self.assertEqual(_calls(source), [("target.done", "apply", line)])

    def test_handler_and_outer_code_are_distinct(self):
        source = """import { apply } from "./actions";
function install(target) {
  target.done = () => { apply(); };
  apply();
}
"""
        self.assertCountEqual(_calls(source, "js"), [("target.done", "apply", 3), ("install", "apply", 4)])

    def test_callback_parameters_and_enclosing_parameters_shadow_the_import(self):
        for head, params in [("object", "apply"), ("object", "{apply}"), ("object, apply: () => void", "")]:
            with self.subTest(head=head, params=params):
                source = f"""import {{ apply }} from "./actions";
function install({head}) {{
  object.done = ({params}) => {{
    apply();
  }};
}}
"""
                self.assertEqual(_calls(source), [])

    def test_no_call_from_non_code_or_nested_anonymous_functions(self):
        source = """import { apply } from "./actions";
function install(target) {
  target.done = async () => {
    // apply();
    const label = `apply()`;
    const pattern = /apply()/;
    queue(() => apply());
    other.apply();
  };
}
"""
        self.assertEqual(_calls(source), [])

    def test_no_reference_to_an_unrelated_inner_binding(self):
        source = """function owner() {
  function apply() {}
}
function install(target) {
  target.done = () => {
    apply();
  };
}
"""
        self.assertEqual(_calls(source), [])

    def test_local_rebindings_and_catch_parameter_do_not_resolve_to_import(self):
        for declaration in (
            "const first = other, apply = second; apply();",
            "const {method: apply} = other; apply();",
            "try {} catch (apply) { apply(); }",
        ):
            with self.subTest(declaration=declaration):
                source = f"""import {{ apply }} from "./actions";
function install(target) {{
  target.done = function () {{
    {declaration}
  }};
}}
"""
                self.assertEqual(_calls(source), [])

    def test_same_callback_name_is_not_a_bare_function_binding(self):
        source = """function apply() {}
function install(target) {
  target.done = () => { apply(); };
  done();
}
"""
        self.assertEqual(_calls(source), [("target.done", "apply", 3)])
