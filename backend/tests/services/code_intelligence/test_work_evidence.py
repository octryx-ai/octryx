from unittest.mock import AsyncMock, Mock

import pytest

from app.services.code_intelligence import work_evidence

REASON = [{"kind": "cause", "quote": "The cache was stale.", "line": 2}]


@pytest.fixture
def extract(monkeypatch):
    monkeypatch.setattr(work_evidence, "work_scope_project_ids", AsyncMock(return_value={"workspace"}))
    extract = Mock(return_value=REASON)
    monkeypatch.setattr(work_evidence, "extract_rationale", extract)
    return extract


def _db(*items):
    db = AsyncMock()
    db.execute.side_effect = [
        [(item_id, key, "jira", "default", "APP", None) for item_id, key, _, _ in items],
        [(item_id, title, text) for item_id, _, title, text in items],
    ]
    return db


async def _attach(description, *, title="Fix lookups", kind="history"):
    row = {"kind": kind, "ticket": "APP-21"}
    await work_evidence.attach_work_evidence(
        _db(("a", "APP-21", title, description)), object(), "workspace", [row])
    return row


@pytest.mark.asyncio
async def test_work_evidence_needs_scope_and_a_unique_work_item(monkeypatch, extract):
    db = AsyncMock()
    row = {"kind": "history", "ticket": "APP-21"}
    allowed = AsyncMock(return_value={"other"})
    monkeypatch.setattr(work_evidence, "work_scope_project_ids", allowed)
    await work_evidence.attach_work_evidence(db, object(), "workspace", [row])
    db.execute.assert_not_awaited()
    allowed.return_value = {"workspace"}
    db = _db(("a", "APP-21", "Fix lookups", "Text"), ("b", "APP-21", "Other", "Text"))
    await work_evidence.attach_work_evidence(db, object(), "workspace", [row])
    assert row == {"kind": "history", "ticket": "APP-21"}
    assert db.execute.await_count == 1
    extract.assert_not_called()
    db = _db(("a", "APP-21", "Fix lookups", None))
    await work_evidence.attach_work_evidence(db, object(), "workspace", [row])
    assert row == {"kind": "history", "ticket": "APP-21", "work_item_id": "a", "work_item_title": "Fix lookups"}


@pytest.mark.asyncio
async def test_history_carries_the_rationale_of_the_unchanged_description(extract):
    text = "\n  The cache was stale.\n"
    assert (await _attach(text))["rationale"] == REASON
    extract.assert_called_once_with(text, refuse=work_evidence._refuse)
    assert "rationale" not in await _attach(text, kind="decision")
    extract.return_value = []
    assert "rationale" not in await _attach(text)


@pytest.mark.asyncio
@pytest.mark.parametrize("description", [
    None,
    " \n",
    "The cache was stale.\npassword: hunter2-example",
    "The cache was stale.\n-----BEGIN PRIVATE KEY-----\nharmless looking line",
])
async def test_an_empty_or_secret_description_keeps_only_the_title(extract, description):
    row = await _attach(description)
    assert row["work_item_title"] == "Fix lookups" and "rationale" not in row
    extract.assert_not_called()


@pytest.mark.asyncio
async def test_a_refused_title_also_withholds_the_rationale(extract):
    row = await _attach("The cache was stale.", title="password: hunter2-example")
    assert row == {"kind": "history", "ticket": "APP-21", "work_item_id": "a"}


@pytest.mark.asyncio
async def test_a_long_description_is_read_up_to_its_last_complete_line(monkeypatch, extract):
    monkeypatch.setattr(work_evidence, "MAX_DESCRIPTION_CHARS", 20)
    await _attach("First line\nsecond line is cut")
    assert extract.call_args.args == ("First line",)
    extract.reset_mock()
    assert "rationale" not in await _attach("x" * 21)
    extract.assert_not_called()


def test_refuse_ignores_outer_whitespace_but_not_secrets():
    assert not work_evidence._refuse("  The cache was stale.\n")
    assert work_evidence._refuse("  password: hunter2-example\n")


@pytest.mark.asyncio
async def test_history_links_keep_their_traces_but_share_one_quote(extract):
    db = _db(("a", "APP-21", "Fix lookups", "Cause: The cache was stale."))
    rows = [{"kind": "history", "ticket": "APP-21"} for _ in range(4)]
    await work_evidence.attach_work_evidence(db, object(), "workspace", rows)
    assert all(row["work_item_id"] == "a" for row in rows)
    assert [row["rationale"] for row in rows if "rationale" in row] == [REASON]
    extract.assert_called_once()


@pytest.mark.asyncio
async def test_too_many_candidates_resolve_nothing(monkeypatch, extract):
    monkeypatch.setattr(work_evidence, "MAX_CANDIDATES", 1)
    db = _db(("a", "APP-21", "One", None), ("b", "APP-22", "Two", None))
    rows = [{"kind": "history", "ticket": key} for key in ("APP-21", "APP-22")]
    await work_evidence.attach_work_evidence(db, object(), "workspace", rows)
    assert rows == [{"kind": "history", "ticket": key} for key in ("APP-21", "APP-22")]
    assert db.execute.await_count == 1


def test_references_and_their_keys_are_bounded(monkeypatch):
    references = [work_evidence.Reference("repo", f"APP-{number}") for number in range(1, 201)]
    assert list(work_evidence._bounded_keys(references)) == references[:work_evidence.MAX_REFERENCES]
    monkeypatch.setattr(work_evidence, "lookup_keys", lambda ticket: (ticket, f"{ticket}-b"))
    monkeypatch.setattr(work_evidence, "MAX_LOOKUP_KEYS", 5)
    found = work_evidence._bounded_keys(references)
    assert list(found) == references[:2] and all(len(keys) == 2 for keys in found.values())
