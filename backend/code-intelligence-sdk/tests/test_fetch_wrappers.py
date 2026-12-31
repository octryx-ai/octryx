"""HTTP evidence for unmodified literal paths forwarded within one script."""

import unittest

from octryx_code_intelligence.contract_evidence import contract_snapshot, read_sites
from octryx_code_intelligence.contract_script import script_contracts


def _source(statement="return fetch(path);", call="return read('/items');"):
    return f"""async function read(path: string): Promise<unknown> {{
  {statement}
}}
export function load() {{
  {call}
}}
"""


class FetchWrappers(unittest.TestCase):
    def test_direct_returns_preserve_consumer_location_and_owner(self):
        source = (
            _source("""
  const result = await fetch(path, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  if (!result.ok) throw new Error('unavailable');
  return result.json();""")
            + "export function next() { return read('/more'); }"
        )
        snapshot = contract_snapshot("client", "revision", {"entry.ts": source})
        sites, _ = read_sites(snapshot)
        self.assertCountEqual(
            [(s.operation, s.method, s.route, s.line, s.complete) for s in sites],
            [("load", "GET", "/items", 8, True), ("next", "GET", "/more", 10, True)],
        )
        self.assertEqual(script_contracts(source).unresolved, 0)

    def test_plain_javascript(self):
        source = "function get(url) { return fetch(url); }\nfunction load() { return get('/items'); }"
        self.assertEqual([s.route for s in script_contracts(source).evidence], ["/items"])

    def test_reject_changed_or_conditional_fetches(self):
        for statement in (
            "const alias = path; return fetch(alias);",
            "path += '/suffix'; return fetch(path);",
            "return fetch(path + '/extra');",
            "return fetch(flag ? path : other);",
            "if (flag) return fetch(path);",
            "return fetch(path, {method: 'POST'});",
            "return fetch(path, { ...options });",
            "return fetch(path, {redirect: 'manual'});",
            "return relay(path);",
            "return fetch(path, {method: 'DELETE'});",
            "return fetch(path, {method: verb});",
            "return fetch(path, {headers: options});",
            "return fetch(path, {headers: { ...headers }});",
            "return fetch(path, {headers: {value: rewrite(path)}});",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(script_contracts(_source(statement)).evidence, ())

    def test_reject_uncertain_call_sites(self):
        for call in (
            "const alias = read; return alias('/items');",
            "return other.read('/items');",
            "if (flag) return read('/items');",
            "return read(flag ? '/items' : '/other');",
            "return read('/items' + suffix);",
            "return read(`/items/${id}`);",
            "return read('/items', options);",
            "return read('/items') || fallback();",
            "return\nread('/items');",
        ):
            with self.subTest(call=call):
                self.assertEqual(script_contracts(_source(call=call)).evidence, ())

    def test_reject_rebinding_and_shadowing(self):
        source = _source()
        for changed in (
            source.replace("load()", "load(read)"),
            source.replace("load()", "load({read})"),
            source.replace("function read", "function fetch"),
            source.replace("path: string", "path: string, fetch"),
            source.replace("function read", "function another"),
            "import { fetch } from './client';\n" + source,
            source + "read = another;",
            source + "globalThis.fetch = another;",
            source + "function read(other) { return other; }",
            "function install() {\n" + source + "}",
        ):
            with self.subTest(changed=changed):
                self.assertEqual(script_contracts(changed).evidence, ())
