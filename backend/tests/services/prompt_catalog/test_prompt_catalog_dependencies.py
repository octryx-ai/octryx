"""The prompt catalog reads the tool definitions directly, and the tools leave the global answer to the retrieval."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.services.knowledge_graph.llm_runtime import KnowledgeLLMUnavailableError
from app.services.knowledge_retrieval import global_answer
from app.services.prompt_catalog import registry, tool_catalog, tool_descriptions
from app.services.prompt_catalog.contract import PromptTemplateUnavailableError
from app.services.prompt_catalog.mcp_descriptions import mcp_description_specs
from app.services.prompt_catalog.out_of_turn import render_prompt_for_scope
from app.tool_contracts.citation_rule import CITATION_RULE
from app.tool_definitions import get_all_definitions
from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt

BACKEND = Path(__file__).resolve().parents[3]
CATALOG = "app.services.prompt_catalog"
RETRIEVAL = "app.services.knowledge_retrieval"
EVIDENCE = [{"cite_as": "[A](https://a.example)", "text": "Deploys run nightly."}]


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    found: dict[str, set[str]] = {}
    for module in index.app_modules:
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
        found.setdefault(package_of(module), set()).update(targets - {package_of(module)})
    return found


def test_the_tool_definitions_do_not_import_the_catalog():
    index = index_sources(app_sources())
    definitions = [name for name in index.app_modules if name.startswith("app.tool_definitions")]
    importers = {name for name in definitions for edge in import_edges(index, name, module_level_only=False)
                 if package_of(edge) == CATALOG}
    assert definitions and importers == set()


def test_the_tools_reach_the_graph_only_through_the_retrieval(graph):
    assert "app.services.knowledge_graph" not in graph["app.tools"]
    assert RETRIEVAL in graph["app.tools"] and "app.tools" not in graph[RETRIEVAL]


def test_neither_the_retrieval_nor_the_catalog_gains_a_cycle_edge(graph):
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    found = {f"python {edge}" for edge in graph_debt(graph)}
    assert sorted(edge for edge in found - known if edge.startswith(
        (f"python cycle {RETRIEVAL} ", f"python cycle {CATALOG} "))) == []


def test_the_tools_read_an_alert_without_the_scheduler(graph):
    assert "app.scheduler" not in graph["app.tools"]
    assert "app.services.action_run_contracts" in graph["app.tools"]


@pytest.mark.parametrize("read", [
    "from app.services.prompt_catalog.registry import prompt_key_registry as r; keys = set(r())",
    "from app.services.prompt_catalog.registry import prompt_key_spec as s; keys = {s(k).key for k in wanted}",
    "from app.services.prompt_catalog.tool_catalog import tool_description_specs as t; keys = {s.key for s in t()}",
])
def test_a_fresh_process_reads_the_tool_keys_without_a_start(read):
    code = (
        "import sys\n"
        "wanted = {'tool.knowledge_search.description', 'tool.get_confluence_page.param.connection',\n"
        "          'tool.get_job_logs.param.connection'}\n"
        f"{read}\n"
        "assert wanted <= keys, wanted - keys\n"
        "assert not {'app.main', 'app.worker_main', 'app.graph_setup'} & set(sys.modules)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr


def test_the_catalog_describes_exactly_the_defined_tools():
    assert tool_catalog.built_in_tool_descriptions() == {
        name: item["function"]["description"] for name, item in get_all_definitions().items()
    }


def test_every_kind_of_key_is_still_found():
    for key in ("evidence.citation_rule", "tool.knowledge_search.description", mcp_description_specs()[0].key):
        assert registry.prompt_key_spec(key) is registry.prompt_key_registry()[key]
    with pytest.raises(PromptTemplateUnavailableError):
        registry.prompt_key_spec("system.no_such_key")


def test_the_citation_rule_has_one_text():
    assert registry.prompt_key_spec(tool_descriptions.CITATION_RULE_KEY).seed == CITATION_RULE
    for name in tool_descriptions.CITATION_RULE_TOOLS:
        assert get_all_definitions()[name]["function"]["description"].endswith(CITATION_RULE)


def _generator(monkeypatch, answer):
    prompts: list[str] = []

    async def generate(prompt):
        prompts.append(prompt)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def build(_db, **_options):
        return generate

    monkeypatch.setattr(global_answer, "build_generate_fn", build)
    return prompts


async def _answer(db, evidence):
    return await global_answer.synthesize_global_answer(db, "how?", project_ids=["w1"], workspace_id="w1",
                                                        evidence=evidence, render_prompt=render_prompt_for_scope)


async def test_the_global_answer_reads_only_the_given_evidence(db, monkeypatch):
    prompts = _generator(monkeypatch, "  Nightly.  ")
    assert await _answer(db, EVIDENCE) == {"global_answer": "Nightly."}
    assert "Deploys run nightly." in prompts[0]
    assert await _answer(db, []) == {} and len(prompts) == 1


async def test_a_failed_synthesis_is_named_and_gives_no_answer(db, monkeypatch):
    _generator(monkeypatch, ValueError("broken"))
    failed = await _answer(db, EVIDENCE)
    assert set(failed) == {"global_answer_error"} and "global_synthesis_failed" in failed["global_answer_error"]
    _generator(monkeypatch, KnowledgeLLMUnavailableError("no runtime"))
    assert await _answer(db, EVIDENCE) == {"global_answer_error": "KnowledgeLLMUnavailableError: no runtime"}
