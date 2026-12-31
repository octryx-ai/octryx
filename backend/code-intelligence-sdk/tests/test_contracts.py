"""Cross-repository contracts link only when both sides have matching source evidence."""

import json
import unittest

from octryx_code_intelligence import Snapshot, Workspace
from octryx_code_intelligence import contracts as module
from octryx_code_intelligence.contracts import contract_snapshot, resolve_contracts

CLIENT = """import requests

def load(item_id):
    return requests.get(f"https://service.example/api/items/{item_id}?full=1")

def screen():
    return load(1)
"""
SERVICE = """from fastapi import FastAPI

app = FastAPI()

@app.get("/api/items/{key}")
def read_item(key):
    return key
"""
DECLARATION = {
    "consumer": "client",
    "consumer_revision": "c1",
    "consumer_path": "client.py",
    "consumer_line": 4,
    "consumer_operation": "load",
    "provider": "service",
    "provider_revision": "p1",
    "provider_path": "api.py",
    "provider_line": 5,
    "provider_operation": "read_item",
    "method": "GET",
    "route": "/api/items/{id}",
}


def client(text=CLIENT):
    return contract_snapshot("client", "c1", {"client.py": text})


def service(text=SERVICE, repository="service"):
    return contract_snapshot(repository, "p1", {"api.py": text})


class ResolveTests(unittest.TestCase):
    def reject(self, code, side, *, snapshots=None, **changes):
        links, warnings = resolve_contracts(snapshots or [client(), service()], [DECLARATION | changes])
        self.assertEqual(links, [])
        self.assertEqual([(w["code"], w["side"], w["index"]) for w in warnings], [(code, side, 0)])

    def test_verified_contract_crosses_the_workspace(self):
        snapshots = [client(), service()]
        links, warnings = resolve_contracts(iter(snapshots), iter([DECLARATION]))
        self.assertEqual(warnings, [])
        self.assertEqual(len(links), 1)
        self.assertEqual((links[0].relation, links[0].evidence_path, links[0].line), ("consumes", "client.py", 4))
        paths = Workspace(snapshots, links).impact(links[0].target)["paths"]
        callers = {(p["repository"], tuple(p["relations"])) for p in paths}
        self.assertIn(("client", ("consumes",)), callers)
        self.assertIn(("client", ("consumes", "calls")), callers)

    def test_evidence_survives_storage(self):
        stored = [Snapshot.from_dict(json.loads(json.dumps(s.as_dict()))) for s in (client(), service())]
        self.assertEqual(len(resolve_contracts(stored, [DECLARATION])[0]), 1)
        self.assertNotIn("service.example", json.dumps(stored[0].as_dict()["nodes"]))

    def test_declaration_without_source_evidence_is_unverified(self):
        plain = Snapshot.from_files("client", "c1", {"client.py": CLIENT})
        self.reject("evidence_missing", "consumer", snapshots=[plain, service()])
        plain = Snapshot.from_files("service", "p1", {"api.py": SERVICE})
        self.reject("evidence_missing", "provider", snapshots=[client(), plain])

    def test_same_names_and_paths_create_nothing(self):
        self.assertEqual(resolve_contracts([client(), service()], []), ([], []))
        self.assertEqual(resolve_contracts([], []), ([], []))

    def test_each_declared_fact_must_agree(self):
        cases = [
            ("revision_mismatch", "consumer", {"consumer_revision": "c0"}),
            ("revision_mismatch", "provider", {"provider_revision": "p0"}),
            ("snapshot_missing", "provider", {"provider": "other"}),
            ("evidence_missing", "consumer", {"consumer_line": 3}),
            ("evidence_missing", "provider", {"provider_path": "other.py"}),
            ("operation_mismatch", "consumer", {"consumer_operation": "screen"}),
            ("operation_mismatch", "provider", {"provider_operation": "load"}),
            ("method_mismatch", "consumer", {"method": "POST"}),
            ("route_mismatch", "consumer", {"route": "/api/items/{id}/"}),
            ("route_mismatch", "consumer", {"route": "/api/items/1"}),
            ("same_repository", None, {"provider": "client"}),
        ]
        for code, side, changes in cases:
            with self.subTest(code=code, side=side, changes=changes):
                self.reject(code, side, **changes)

    def test_provider_must_match_too(self):
        self.reject("method_mismatch", "provider", snapshots=[client(), service(SERVICE.replace("app.get", "app.put"))])
        self.reject("route_mismatch", "provider", snapshots=[client(), service(SERVICE.replace("/api/", "/v2/"))])

    def test_incomplete_paths_are_unverified(self):
        based = client(CLIENT.replace("https://service.example", "{BASE}"))
        self.reject("path_incomplete", "consumer", snapshots=[based, service()])
        router = service(SERVICE.replace("FastAPI", "APIRouter"))
        self.reject("path_incomplete", "provider", snapshots=[client(), router])

    def test_repeated_provider_endpoint_is_ambiguous(self):
        repeated = service(SERVICE + '\n@app.get("/api/items/{other}")\ndef again(other):\n    return other\n')
        self.reject("ambiguous", "provider", snapshots=[client(), repeated])

    def test_one_call_cannot_have_two_providers(self):
        other = service(repository="other")
        links, warnings = resolve_contracts(
            [client(), service(), other], [DECLARATION, DECLARATION | {"provider": "other"}]
        )
        self.assertEqual(links, [])
        self.assertEqual([(w["code"], w["index"]) for w in warnings], [("ambiguous", 0), ("ambiguous", 1)])

    def test_duplicate_declaration_links_once(self):
        same = DECLARATION | {"route": "/api/items/{x}"}
        links, warnings = resolve_contracts([client(), service()], [DECLARATION, same])
        self.assertEqual(len(links), 1)
        self.assertEqual([(w["code"], w["index"]) for w in warnings], [("duplicate_declaration", 1)])

    def test_invalid_declarations(self):
        missing = {key: value for key, value in DECLARATION.items() if key != "route"}
        invalid = [
            None,
            missing,
            DECLARATION | {"verified": True},
            DECLARATION | {"consumer_line": True},
            DECLARATION | {"provider_line": 0},
            DECLARATION | {"consumer": ""},
            DECLARATION | {"method": "get"},
            DECLARATION | {"route": "https://service.example/api"},
            DECLARATION | {"route": "/files/{path:path}"},
            DECLARATION | {"route": 3},
        ]
        links, warnings = resolve_contracts([client(), service()], invalid)
        self.assertEqual(links, [])
        self.assertEqual([w["code"] for w in warnings], ["invalid_declaration"] * len(invalid))
        self.assertEqual([w["index"] for w in warnings], list(range(len(invalid))))

    def test_one_snapshot_per_repository(self):
        with self.assertRaises(ValueError):
            resolve_contracts([client(), client()], [])

    def test_declaration_limit(self):
        limit = module.MAX_DECLARATIONS
        self.addCleanup(setattr, module, "MAX_DECLARATIONS", limit)
        module.MAX_DECLARATIONS = 1
        with self.assertRaises(ValueError):
            resolve_contracts([client(), service()], [DECLARATION, DECLARATION])

    def test_malformed_stored_evidence_is_ignored(self):
        data = client().as_dict()
        node = next(n for n in data["nodes"] if "http_contracts" in n)
        node["http_contracts"] = [{**node["http_contracts"][0], "complete": 1}, "text"]
        links, warnings = resolve_contracts([Snapshot.from_dict(data), service()], [DECLARATION])
        self.assertEqual(links, [])
        self.assertEqual([w["code"] for w in warnings], ["invalid_evidence", "evidence_missing"])


if __name__ == "__main__":
    unittest.main()
