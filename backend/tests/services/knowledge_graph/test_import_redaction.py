"""Federation must persist only the row returned by the local export control."""

import json

from app.services.knowledge_graph.federation.clearance import EXPORT_CONTROL, admissible_rows


def test_recheck_keeps_redactions_on_nodes_claims_and_edges():
    email = "person@example.org"
    package = {
        "export_control": EXPORT_CONTROL,
        "nodes": [{"description": f"Contact {email}", "claims": [{"statement": f"Notify {email}"}]}],
        "edges": [{"description": f"Owner {email}"}],
    }
    nodes, edges, counts = admissible_rows(package)
    assert not any(counts.values())
    assert nodes[0]["claims"][0]["statement"] and edges[0]["description"]
    assert email not in json.dumps([nodes, edges])
    assert email in json.dumps(package)
