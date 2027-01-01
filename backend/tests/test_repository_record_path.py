"""A run finds its repository's coding setup also for Bitbucket Server records, whose path
``bitbucket/projects/SHOP/repos/demo-shop`` must match the run's ``shop/demo-shop``."""

import pytest

from app.services.repository_identity import central_source_id, parse_repository, record_path, run_reference


def test_server_record_names_match_the_runs_owner_and_repository():
    ref = parse_repository("bitbucket:SHOP/demo-shop")
    assert record_path("bitbucket/projects/SHOP/repos/demo-shop") == ref.path.lower()
    assert record_path("projects/SHOP/repos/demo-shop/") == "shop/demo-shop"
    assert record_path("acme/textkit") == "acme/textkit"
    assert record_path("demo-shop") == "demo-shop"
    assert record_path(None) == ""


def test_snapshot_record_names_carry_the_provider_first():
    assert record_path("github/acme/textkit") == "acme/textkit"
    assert record_path("bitbucket/SHOP/demo-shop") == "shop/demo-shop"


@pytest.mark.parametrize(("provider", "scope", "key", "expected"), [
    ("github", None, None, "github:acme/textkit"),
    ("knowledge_snapshot", {"remote": "https://gitlab.example.test/acme/textkit"}, None, "gitlab:acme/textkit"),
    ("knowledge_snapshot", {"remote": "https://git.example.test/bitbucket/scm/acme/textkit"}, None,
     "bitbucket:acme/textkit"),
    ("knowledge_snapshot", {"remote": "https://git.example.test/acme/textkit"}, "GitHub-main", "github:acme/textkit"),
    ("knowledge_snapshot", "not a mapping", "other-main", None),
    ("knowledge_snapshot", None, None, None),
])
def test_a_snapshot_record_takes_its_provider_from_its_source(provider, scope, key, expected):
    assert run_reference("acme/textkit", provider, source_scope=scope, source_key=key) == expected


def test_a_reference_needs_an_owner_and_a_repository():
    assert run_reference("textkit", "github") is None
    assert run_reference(None, "github") is None


def test_the_central_source_of_a_record():
    assert central_source_id({"central_source": {"connector_id": " c-1 "}}) == "c-1"
    assert central_source_id({"central_source": None}) == central_source_id(None) == ""
