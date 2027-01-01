"""Literal HTTP evidence: what is read, and what stays explicitly unresolved."""

import unittest

from octryx_code_intelligence import Snapshot
from octryx_code_intelligence.contract_evidence import attach_contract_evidence, contract_snapshot
from octryx_code_intelligence.contract_model import normalize_route, url_route
from octryx_code_intelligence.contract_python import python_contracts
from octryx_code_intelligence.contract_script import script_contracts


def found(extraction):
    return [(e.method, e.route, e.line, e.complete) for e in extraction.evidence]


class RouteTests(unittest.TestCase):
    def test_parameters_are_compared_by_position(self):
        for route in ("/a/{id}", "/a/{id:int}", "/a/:id", "/a/{}"):
            self.assertEqual(normalize_route(route), "/a/{}")
        self.assertEqual(normalize_route("/"), "/")
        self.assertEqual(normalize_route("/a/"), "/a/")
        self.assertEqual(normalize_route("/A"), "/A")

    def test_unsupported_routes(self):
        for route in ("", "a", "//a", "/a//b", "/a/../b", "/a/*", "/a/:id?", "/a/{p:path}", "/a-{id}", "/a?b=1", None):
            with self.subTest(route=route):
                self.assertIsNone(normalize_route(route))

    def test_urls(self):
        self.assertEqual(url_route(["https://h:80/a?q=/b"], root_relative=False), ("/a", True))
        self.assertEqual(url_route(["https://h"], root_relative=False), ("/", True))
        self.assertEqual(url_route(["/a"], root_relative=True), ("/a", True))
        self.assertEqual(url_route(["/a"], root_relative=False), ("/a", False))
        self.assertEqual(url_route([None, "/a/", None], root_relative=True), ("/a/{}", False))
        self.assertEqual(url_route(["https://", None, "/a"], root_relative=True), ("/a", False))
        for parts in (["a"], ["//h/a"], ["/a", None], ["/{id}"], ["/:id"], ["https://u:p@h/a"], ["/\x00"], []):
            with self.subTest(parts=parts):
                self.assertIsNone(url_route(parts, root_relative=True))


class PythonTests(unittest.TestCase):
    def test_calls(self):
        source = (
            "import httpx as http\nfrom requests import post, request\n"
            "async def run():\n"
            '    http.get("https://h/a")\n'
            '    post(url="https://h/b")\n'
            '    request("patch", "https://h/c")\n'
            "    async with http.AsyncClient() as client:\n"
            '        await client.delete("https://h/d")\n'
            '        await client.get("/e")\n'
        )
        self.assertEqual(
            sorted(found(python_contracts(source)), key=lambda item: item[2]),
            [("GET", "/a", 4, True), ("POST", "/b", 5, True), ("PATCH", "/c", 6, True), ("DELETE", "/d", 8, True),
             ("GET", "/e", 9, False)],
        )  # fmt: skip

    def test_computed_calls_are_counted(self):
        source = "import requests\ndef f(u, m):\n    requests.get(u)\n    requests.request(m, 'https://h/')\n"
        result = python_contracts(source)
        self.assertEqual((result.evidence, result.unresolved), ((), 2))

    def test_text_shadowing_and_lookalikes_are_not_calls(self):
        for source in (
            "# requests.get('https://h/a')\nX = \"requests.get('https://h/a')\"\n",
            "import requests\ndef f(requests):\n    requests.get('https://h/a')\n",
            "from .requests import get\ndef f():\n    get('https://h/a')\n",
            "def f(cache):\n    cache.get('https://h/a')\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(python_contracts(source).evidence, ())

    def test_unreadable_source(self):
        for source in ("def f(:\n", "from requests import *\n"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                python_contracts(source)

    def test_router_prefixes(self):
        source = (
            "from fastapi import APIRouter, FastAPI\napp = FastAPI()\n"
            'router = APIRouter(prefix="/items")\n'
            '@router.get("/{key}")\ndef read(key): pass\n'
            '@router.api_route("", methods=["POST", "PUT"])\ndef write(): pass\n'
        )
        self.assertEqual(
            found(python_contracts(source)),
            [("GET", "/items/{}", 4, False), ("POST", "/items", 6, False), ("PUT", "/items", 6, False)],
        )
        mounted = found(python_contracts(source + 'app.include_router(router, prefix="/api")\n'))
        self.assertEqual(mounted[0], ("GET", "/api/items/{}", 4, True))
        computed = found(python_contracts(source + "app.include_router(router, prefix=PREFIX)\n"))
        self.assertEqual(computed[0], ("GET", "/items/{}", 4, False))

    def test_mounted_app_is_incomplete(self):
        route = '@app.get("/a")\ndef a(): pass\n'
        for setup in ("app = FastAPI(root_path='/x')\n", "app = FastAPI()\nmain = FastAPI()\nmain.mount('/x', app)\n"):
            with self.subTest(setup=setup):
                result = python_contracts("from fastapi import FastAPI\n" + setup + route)
                self.assertEqual([item[3] for item in found(result)], [False])


class ScriptTests(unittest.TestCase):
    def test_fetch(self):
        source = (
            "export async function run(id) {\n"
            '  await fetch("/a");\n'
            "  await fetch(`/b/${encodeURIComponent(id)}?x=${id}`, { headers: { method: 'x' }, method: 'POST' });\n"
            "  await window.fetch(`${BASE}/c`, { method: 'PUT', body },);\n"
            '  await fetch("https://h/d", {});\n'
            "}\n"
        )
        self.assertEqual(
            found(script_contracts(source)),
            [("GET", "/a", 2, True), ("POST", "/b/{}", 3, True), ("GET", "/d", 5, True)],
        )

    def test_unknown_methods_and_urls_are_counted(self):
        source = (
            "fetch('/a', options);\nfetch('/a', { ...options });\nfetch('/a', { method });\n"
            "fetch('/a', { method: verb });\nfetch('/a', { [key]: 'POST' });\nfetch(url);\nfetch('/a' + id);\n"
        )
        result = script_contracts(source)
        self.assertEqual((result.evidence, result.unresolved), ((), 7))

    def test_comments_strings_and_shadowing(self):
        for source in (
            "// fetch('/a')\n/* fetch('/a') */\nconst x = \"fetch('/a')\"; const y = `fetch('/a')`;",
            "import { fetch } from './http';\nfetch('/a');",
            "function run(fetch) { fetch('/a'); }",
            "function fetch(u) {}\nfetch('/a');",
            "const r = /['\"`]/; // fetch('/a')\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(script_contracts(source).evidence, ())
        self.assertEqual(found(script_contracts("const r = /['\"`]/;\nfetch('/a');")), [("GET", "/a", 2, True)])

    def test_unreadable_source(self):
        for source in ("/* open", "const a = `open", "const a = `${open"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                script_contracts(source)

    def test_express(self):
        for setup in ('import express from "express";\nconst app = express();\n',
                      'const express = require("express");\nconst app: Express = express();\n'):  # fmt: skip
            source = setup + 'app.get("/a/:id", auth, read);\napp.get("title");\napp.post("/b", (q, s) => {});\n'
            with self.subTest(setup=setup):
                result = script_contracts(source)
                self.assertEqual(found(result), [("GET", "/a/{}", 3, True)])
                self.assertEqual((result.evidence[0].handler, result.unresolved), ("read", 1))

    def test_express_mounts_and_lookalikes(self):
        header = 'import express from "express";\n'
        for setup in ("const app = express.Router();\n", 'const app = express();\nmain.use("/x", app);\n'):
            with self.subTest(setup=setup):
                self.assertFalse(script_contracts(header + setup + 'app.get("/a", read);\n').evidence[0].complete)
        self.assertEqual(script_contracts('const app = other();\napp.get("/a", read);\n').evidence, ())


class SnapshotEvidenceTests(unittest.TestCase):
    def test_script_operations_and_warnings(self):
        files = {
            "api.ts": 'import express from "express";\nconst app = express();\nfunction read(q, s) {\n}\n'
            'app.get("/a", read);\napp.get("/b", missing);\n',
            "web.ts": "export function load() {\n  return fetch('/a');\n}\nfetch('/outside');\n",
            "bad.py": "def f(:\n",
        }
        snapshot = contract_snapshot("r", "v", files)
        owners = {n["name"]: n["http_contracts"] for n in snapshot.as_dict()["nodes"] if "http_contracts" in n}
        self.assertEqual(
            owners,
            {
                "read": [{"side": "provider", "method": "GET", "route": "/a", "line": 5, "complete": True}],
                "load": [{"side": "consumer", "method": "GET", "route": "/a", "line": 2, "complete": True}],
            },
        )
        warnings = snapshot.as_dict()["warnings"]
        self.assertIn("1 HTTP calls or routes without contract evidence: api.ts", warnings)
        self.assertIn("1 HTTP calls or routes without contract evidence: web.ts", warnings)
        self.assertIn("contract evidence unreadable: bad.py", warnings)

    def test_graph_identity_and_inputs_stay_unchanged(self):
        files = {"a.py": "import requests\ndef f():\n    requests.get('https://h/a')\n"}
        plain = Snapshot.from_files("r", "v", files).as_dict()
        data = contract_snapshot("r", "v", files).as_dict()
        self.assertEqual([n["id"] for n in data["nodes"]], [n["id"] for n in plain["nodes"]])
        self.assertEqual(data["edges"], plain["edges"])
        rows, _ = attach_contract_evidence(data["nodes"], {"a.py": "def f():\n    pass\n"})
        self.assertFalse(any("http_contracts" in row for row in rows))
        self.assertTrue(any("http_contracts" in row for row in data["nodes"]))

    def test_a_route_read_from_part_of_the_sources_is_incomplete(self):
        files = {"api.py": 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/a")\ndef a(): pass\n'}
        nodes = Snapshot.from_files("r", "v", files).as_dict()["nodes"]
        for options, complete in (({}, True), ({"all_sources": False}, False)):
            with self.subTest(options=options):
                rows, _ = attach_contract_evidence(nodes, files, **options)
                found_rows = [item for row in rows for item in row.get("http_contracts", ())]
                self.assertEqual([(item["route"], item["complete"]) for item in found_rows], [("/a", complete)])


if __name__ == "__main__":
    unittest.main()
