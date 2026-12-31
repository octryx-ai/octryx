"""Explorer reads count only what paging needs, never the whole Workspace graph."""

from contextlib import contextmanager

import pytest
from sqlalchemy import event

from app.services.knowledge.structured.evidence_mentions import _hits
from app.services.knowledge.structured.facts import node_id
from app.services.knowledge.structured.match_pages import match_page
from app.services.knowledge.structured.profile_types import LAYERS
from app.services.knowledge.structured.workspace_graph import build_workspace_graph
from app.services.knowledge.structured.workspace_profile import workspace_profile_id
from tests.services.knowledge.structured.test_explorer_match_pages import TERM, _isolated
from tests.services.knowledge.structured.test_structured_graph_surfacing import _full


@contextmanager
def _statements(db):
    seen = []

    def record(_conn, _cursor, statement, *_args):
        seen.append(statement)

    event.listen(db.bind.sync_engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(db.bind.sync_engine, "before_cursor_execute", record)


@pytest.mark.parametrize("mode,allowed", [
    ("overview", "row_number("),  # ranks each type's best-connected nodes
    ("query", "lower("),  # counts the matches of the term, for paging
    ("focus", None),
    ("expand", None),
])
async def test_graph_reads_never_count_the_whole_workspace(db, mode, allowed):
    _, auth = await _full(db)
    incident = node_id("Incident", "servicenow:INC0000105")
    options = {"overview": {}, "query": {"query": "Checkout"}, "focus": {"focus_node_id": incident},
               "expand": {"expand_node_id": incident, "current_node_ids": frozenset({incident})}}[mode]
    with _statements(db) as seen:
        graph = await build_workspace_graph(db, runtime=None, authorized=auth, **options)
    assert graph["mode"] == mode and graph["nodes"]
    counting = [statement.lower() for statement in seen if "count(" in statement.lower()]
    assert bool(counting) == bool(allowed)
    assert all(allowed in statement for statement in counting)
    stats = graph["stats"]
    assert stats["shown_nodes"] == len(graph["nodes"]) and stats["shown_edges"] == len(graph["edges"])
    assert stats["total_nodes"] is None and stats["total_edges"] is None
    assert stats["totals_by_store"] == {"extracted": None, "structured": None}


async def test_a_match_page_and_its_total_share_one_label_scan(db):
    _, auth = await _full(db)
    expected = await _isolated(db, auth, 7)
    profile_id = await workspace_profile_id(db, auth.project_id)

    async def read(page, query=TERM):
        return await match_page(db, auth, profile_id=profile_id, layers=LAYERS, query=query, max_nodes=10, page=page)

    with _statements(db) as seen:
        first = await read(0)
    assert len(seen) == 1
    second, late = await read(2), await read(99)
    assert (first.total, len(first.node_ids), first.has_next) == (7, 5, True)
    assert set(first.node_ids + second.node_ids) == expected
    assert late == second and not late.has_next
    for page in (0, 1, 99):
        nothing = await read(page, "no-such-label")
        assert (nothing.node_ids, nothing.total, nothing.page) == ((), 0, min(page, 1))


async def test_mention_pages_keep_the_full_total_and_stay_disjoint(db):
    _, auth = await _full(db)
    everything = await _hits(db, auth, "Checkout", None, 100, 0)
    assert len(everything) > 2 and {row.total for row in everything} == {len(everything)}
    paged = [row for offset in range(len(everything)) for row in await _hits(db, auth, "Checkout", None, 1, offset)]
    assert paged == everything
