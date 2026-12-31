"""A fresh interpreter with only some packs on disk: accounts, connections and routes of the others do not exist."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]
PACKS = BACKEND / "app" / "connector_packs"

_PROBE = """
import asyncio, json, sys
from pathlib import Path
from types import SimpleNamespace

import app.connector_registry as registry
registry.PACKS = Path(sys.argv[1])
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
registry.provider_modules.cache_clear()
import app.connector_packs as host
host.__path__ = [sys.argv[1]]

import app.main
from app.api.routes.workspaces import workspace_work_me
from app.services.linked_accounts import contract, resolution, store
from app.services.named_connections import descriptors, error_sentences, grants, workspace_routes
from app.services.named_connections.descriptors import aws, ci, cloud, kubernetes, observability, scm

def refusal(call):
    try:
        call()
    except contract.LinkedAccountError as error:
        return error.message

def forwarded(module, name):
    return getattr(module, name, None) is not None

atlassian = contract.PLATFORMS.get("atlassian")
stored = SimpleNamespace(platform="github", username="alice", account_id=None)
print("PROBE " + json.dumps({
    "providers": sorted(registry.providers()),
    "catalog": store.platform_catalog(),
    "lookups": sorted({x.tool for spec in contract.PLATFORMS.values() for x in spec.lookups}),
    "id_refusal": refusal(lambda: contract.normalized_identifier(atlassian, "x y")) if atlassian else None,
    "unknown": refusal(lambda: contract.platform("absent")),
    "scm": {name: resolution.scm_platform(name, cloud=True) for name in ("bitbucket", "github", "gitlab")},
    "stored_github": store.identifier_of(stored),
    "connections": sorted(descriptors.DESCRIPTORS),
    "forwarded": sorted(name for module, name in (
        (aws, "AWS"), (ci, "JENKINS"), (cloud, "AZURE"), (cloud, "GCP"), (kubernetes, "KUBERNETES"),
        (observability, "GRAFANA"), (observability, "LOKI"), (observability, "PROMETHEUS"),
        (scm, "BITBUCKET"), (scm, "GITHUB"), (scm, "GITLAB")) if forwarded(module, name)),
    "work_me": sorted(method for route in workspace_work_me.router.routes for method in route.methods),
    "sentences": " ".join(error_sentences.SENTENCES.values()),
    "github_signs_in": grants.has_credentials("github", {"github_token": "x"}),
    "github_routes": asyncio.run(workspace_routes.effective_connections(None, "github", "w"))
                     if "github" not in descriptors.DESCRIPTORS else None,
    "pack_modules": sorted({name.split(".")[2] for name in sys.modules if name.startswith("app.connector_packs.")}),
}))
"""


def _probe(tmp_path: Path, *keys: str) -> dict:
    root = tmp_path / "packs"
    root.mkdir()
    shutil.copyfile(PACKS / "settings.py", root / "settings.py")
    for key in keys:
        shutil.copytree(PACKS / key, root / key, ignore=shutil.ignore_patterns("__pycache__"))
    result = run_python_probe(_PROBE, str(root), cwd=BACKEND)
    assert result.returncode == 0, result.stderr[-3000:]
    [line] = [line for line in result.stdout.splitlines() if line.startswith("PROBE ")]
    found = json.loads(line.removeprefix("PROBE "))
    assert found["providers"] == sorted(keys)
    assert set(found["pack_modules"]) <= {"settings", *keys}
    assert found["connections"] == sorted(keys)
    assert found["forwarded"] == sorted(key.upper() for key in keys if key != "jira")
    return found


def test_without_packs_nothing_is_offered(tmp_path):
    found = _probe(tmp_path)
    assert found["catalog"] == [] and found["lookups"] == [] and found["work_me"] == []
    assert found["unknown"] == "No installed connector offers linked accounts."
    assert set(found["scm"].values()) == {""} and found["stored_github"] == ""
    assert found["github_signs_in"] is False and found["github_routes"] == []
    assert not any(name in found["sentences"].lower() for name in ("jira", "servicenow", "atlassian"))


def test_jira_alone_offers_only_its_accounts(tmp_path):
    found = _probe(tmp_path, "jira")
    assert [row["platform"] for row in found["catalog"]] == ["atlassian", "jira_server"]
    assert found["lookups"] == ["search_jira_users"] and found["work_me"] == ["DELETE", "GET", "PUT"]
    assert found["id_refusal"] == ("An Atlassian account id is '<number>:<uuid>' or 24 hex characters "
                                   "(Jira: Profile → the id in the address).")
    assert "bitbucket" not in json.dumps(found["catalog"]).lower() and found["scm"]["bitbucket"] == ""


def test_bitbucket_alone_names_no_jira(tmp_path):
    found = _probe(tmp_path, "bitbucket")
    assert [row["platform"] for row in found["catalog"]] == ["atlassian", "bitbucket_server"]
    assert found["lookups"] == ["search_bitbucket_users"] and found["work_me"] == []
    assert found["scm"]["bitbucket"] == "atlassian"
    assert "jira" not in json.dumps([found["catalog"], found["id_refusal"], found["unknown"]]).lower()


@pytest.mark.parametrize("keys", [("github", "gitlab"), ("aws", "kubernetes", "grafana")])
def test_other_selections_offer_exactly_their_own(tmp_path, keys):
    found = _probe(tmp_path, *keys)
    accounts = [key for key in keys if key in {"github", "gitlab"}]
    assert [row["platform"] for row in found["catalog"]] == accounts
    assert found["lookups"] == [] and found["work_me"] == [] and found["id_refusal"] is None
    assert found["stored_github"] == ("alice" if "github" in keys else "")
    assert found["github_signs_in"] is ("github" in keys)
