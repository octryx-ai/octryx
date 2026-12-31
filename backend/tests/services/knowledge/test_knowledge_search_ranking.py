"""The shared search ranking is a leaf, and the chunk layer no longer leads into the knowledge graph."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.knowledge_search_ranking import keyword_signal, visible_scored
from tests.guards._import_cycles import cycles, import_time_cycles
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, python_edges

RANKING = "app.services.knowledge_search_ranking"
CHUNKING = "app.services.knowledge_chunking"
GRAPH = "app.services.knowledge_graph"


@pytest.fixture(scope="module")
def index():
    return index_sources(app_sources())


@pytest.fixture(scope="module")
def graph(index):
    return python_edges(index)[0]


def test_both_searches_use_the_leaf_and_the_chunk_layer_does_not_import_the_graph(graph):
    assert graph[RANKING] == set()
    assert RANKING in graph[CHUNKING] and RANKING in graph[GRAPH]
    assert GRAPH not in graph[CHUNKING]


def test_the_split_adds_no_cycle_edge_and_no_load_cycle(index, graph):
    known = set(BASELINE.read_text().splitlines())
    for source in (CHUNKING, GRAPH):
        for component in (set(found) for found in cycles(graph) if source in found):
            new = {target for target in graph[source] & component if f"python cycle {source} -> {target}" not in known}
            assert not new
    assert not [found for found in import_time_cycles(index) if any(m.startswith((CHUNKING, GRAPH)) for m in found)]


@pytest.mark.parametrize(
    ("query", "haystack", "name", "expected"),
    [
        ("", "text", "", 0.0),
        ("deploy", "", "", 0.0),
        ("deploy guide", "The Deploy Guide", "", 1.0),
        ("guide deploy", "The deploy guide", "", 0.7),
        ("deploy missing", "The deploy guide", "", 0.25),
        ("who is the", "nothing here", "", 0.0),
        ("where is gitops used", "other", "gitops", 1.0),
        ("where is demo-shop-gitops", "other", "gitops", 0.0),
    ],
)
def test_the_keyword_signal_keeps_its_steps(query, haystack, name, expected):
    assert keyword_signal(query, haystack, name=name) == expected


@pytest.mark.asyncio
async def test_hidden_rows_never_use_up_the_limit():
    scored = [(SimpleNamespace(id=number), 1.0) for number in range(250)]
    batches = []

    async def visible(rows):
        batches.append(len(rows))
        return [row for row in rows if row.id >= 150]

    kept = await visible_scored(scored, 3, visible)
    assert [row.id for row, _ in kept] == [150, 151, 152]
    assert batches == [100, 100]
    assert await visible_scored(scored, 2, None) == scored[:2]
