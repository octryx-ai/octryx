from __future__ import annotations

from types import SimpleNamespace

from app.services.workflow_runs.octryx.phase_brief import MAX_GLOSSARY_CHARS, phase_brief

GLOSSARY = [{"term": "Request", "definition": "What a customer asks for.", "synonyms": ["Client ask"],
             "avoid": ["ticket"]},
            {"term": "Build", "definition": "", "synonyms": [], "avoid": []}]


def _contract(title: str, description: str = "") -> dict:
    phase = {"title": "Implement", "node_id": "implement", "capability_class": "read_only", "checks": [],
             "path_rules": {}, "protected_files": [], "how_to_run_tests": ""}
    return {"phase": phase, "work_item": {"title": title, "description": description}}


def test_only_the_terms_the_work_uses_reach_the_brief():
    run = SimpleNamespace(context={"workspace_glossary": GLOSSARY}, limits={})
    brief = phase_brief(run, _contract("Show each client ask on the board"))
    assert "The team's own words in this work" in brief
    assert "- Request: What a customer asks for.; also: Client ask; avoid: ticket" in brief
    assert "- Build" not in brief


def test_no_glossary_or_no_match_adds_nothing_and_a_long_one_is_cut():
    assert "team's own words" not in phase_brief(SimpleNamespace(context={}, limits={}), _contract("Request"))
    assert "team's own words" not in phase_brief(
        SimpleNamespace(context={"workspace_glossary": GLOSSARY}, limits={}), _contract("Fix the login"))
    many = [{"term": f"term{index}", "definition": "x" * 300, "synonyms": [], "avoid": []} for index in range(20)]
    run = SimpleNamespace(context={"workspace_glossary": many}, limits={})
    brief = phase_brief(run, _contract(" ".join(f"term{index}" for index in range(20))))
    lines = [line for line in brief.splitlines() if line.startswith("- term")]
    assert 0 < len(lines) < 20 and sum(len(line) for line in lines) <= MAX_GLOSSARY_CHARS
