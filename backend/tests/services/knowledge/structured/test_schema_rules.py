import pytest

from app.services.knowledge.structured.graph_schema import _taxonomy
from app.services.knowledge.structured.profile import default_profile_document, parse_profile
from app.services.knowledge.structured.profile_types import StructuredProfileError


def test_taxonomy_never_promotes_observations():
    raw = default_profile_document()
    raw["schema"] = {"broader": [["Port", "Network"]], "relations": [["A", "uses", "B"]]}
    profile = parse_profile(raw, workspace_revision=3)
    assert profile.profile_id.endswith("-w3")
    result = _taxonomy({"group": {
        "a": {"category": "Network", "subcategory": "Port"},
        "b": {"category": "Shipping", "subcategory": "Port"},
        "c": {"category": "Hidden", "subcategory": "Port", "stub": True},
    }}, profile.schema)
    assert result["distinct"] == 2
    assert [row["status"] for row in result["pairs"]] == ["approved", "suggested"]
    assert all(row["ambiguous"] for row in result["pairs"])
    assert profile.schema.classify("B", "uses", "A") == "violation"
    raw["schema"]["broader"].append(["Network", "Port"])
    with pytest.raises(StructuredProfileError, match="Cyclic"):
        parse_profile(raw)
