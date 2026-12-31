"""Historical API keys and document identities survive a provider change."""

from app.compatibility.knowledge import page_identity, read_ticket, redact_ticket_keys, stored_page_label, ticket_fields


def test_page_ids_do_not_merge_across_different_sources():
    legacy = page_identity(None, "12", "Title")
    assert legacy == page_identity("confluence", "12", "Renamed") == ("page-12", "confluence:12")
    other = page_identity("other", "12", "Title")
    assert other == ("other-page-12", "other:12")


def test_conflicting_field_names_keep_redaction_enabled():
    assert redact_ticket_keys({})
    assert not redact_ticket_keys({"redact_jira_keys": False})
    assert not redact_ticket_keys({"redact_ticket_keys": False})
    for old in (True, False):
        assert redact_ticket_keys({"redact_jira_keys": old, "redact_ticket_keys": not old})


def test_legacy_ticket_input_and_neutral_output_agree():
    assert read_ticket({"jira": "KEY-1"}) == "KEY-1"
    assert read_ticket({"ticket": None, "jira": "KEY-1"}) is None
    assert ticket_fields("KEY-1") == {"jira": "KEY-1", "ticket": "KEY-1"}


def test_provider_labels_are_preserved_on_review_receipts():
    assert stored_page_label({"title": "Guide"}) == "Confluence"
    assert stored_page_label({"title": "Guide", "provider_label": "Manuals"}) == "Manuals"
