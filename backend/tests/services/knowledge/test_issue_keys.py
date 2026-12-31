from types import SimpleNamespace

from app.services.knowledge.retrieval.issue_keys import issue_keys, issue_rank, title_rank


def test_ticket_identity_is_exact_and_case_insensitive():
    keys = issue_keys("See https://example.org/browse/team3-42, TEAM3-42 and OPS-8")
    assert keys == ("TEAM3-42", "OPS-8")
    assert title_rank("# TEAM3-42: Title", keys) == 0
    assert title_rank("# TEAM3-420: Title", keys) == 2
    assert issue_keys("Manual 1.80") == ()
    hit = SimpleNamespace(
        source_title="TEAM3-42: Title", source_url="https://example.org/browse/TEAM3-42", span_ordinal=1
    )
    assert issue_rank(SimpleNamespace(evidence=hit), keys) == (0, False)
    hit.source_url = "https://example.org/browse/TEAM3-420"
    assert issue_rank(SimpleNamespace(evidence=hit), keys) == (2, True)


def test_incidents_and_changes_require_a_matching_record_url():
    keys = issue_keys("inc0000123, CHG0000456 and INC0000123, XINC0000123, INC123")
    assert keys == ("INC0000123", "CHG0000456")
    origin = "https://example.org/nav_to.do?uri="
    suffix = ".do%3Fsys_id%3D" + "a" * 32
    hit = SimpleNamespace(
        source_title="CHG0000456: Update", source_url=origin + "change_request" + suffix, span_ordinal=1
    )
    item = SimpleNamespace(evidence=hit)
    assert issue_rank(item, keys) == (1, False)
    hit.source_url = origin + "incident" + suffix
    assert issue_rank(item, keys) == (2, True)
    hit.source_title = "INC0000123: Alert"
    assert issue_rank(item, keys) == (0, False)
    hit.source_url = "https://example.org/browse/INC0000123"
    assert issue_rank(item, keys) == (2, True)


def test_cross_provider_order_and_bound_are_taken_from_the_query():
    assert issue_keys("chg0000001 OPS-8 INC0000002 OPS-8 ENG-1") == ("CHG0000001", "OPS-8", "INC0000002")
