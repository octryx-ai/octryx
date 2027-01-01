"""A numeric reference belongs to the repository that names it, and GitHub is asked only about selected ones."""

from unittest.mock import AsyncMock

import pytest

from app.models import WorkItem
from app.services.code_intelligence import work_evidence
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

pytestmark = pytest.mark.asyncio

ISSUE = {"title": "Stale cache", "description": "Cause: The cache was stale after a restart.", "url": "ignored"}
CLOSED = {"operation_policy": {"read": False}}


def _lookup_keys(reference):
    number = reference.rpartition("#")[2]
    return (reference, number, f"#{number}") if number.isdigit() else (reference,)


def _matches_source(reference, *, remote_url, source_key, source_url, **_):
    if "#" not in reference:
        return source_key == reference
    return bool(remote_url) and source_url == f"{remote_url}/issues/{reference.rpartition('#')[2]}"


def _github_target(reference, *, remote_url, provider):
    if provider != "github" or "#" not in reference:
        return None
    owner, name = remote_url.split("/")[-2:]
    return owner, name, int(reference.rpartition("#")[2])


@pytest.fixture
def github(monkeypatch):
    for name, stand_in in (
        ("lookup_keys", _lookup_keys), ("matches_source", _matches_source),
        ("work_scope_project_ids", AsyncMock(return_value=None)),
    ):
        monkeypatch.setattr(work_evidence, name, stand_in)

    async def answer(_db, _user, _workspace, targets):
        return {target: dict(ISSUE) for target in targets}

    monkeypatch.setattr("app.connector_packs.github.issue_evidence.github_target", _github_target)
    github = AsyncMock(side_effect=answer)
    monkeypatch.setattr("app.connector_packs.github.issue_evidence.read", github)
    return github


async def _repository(db, workspace, name, **fields):
    return await add_repository(
        db, workspace, name, **{"provider": "github", "remote_url": f"https://github.com/acme/{name}", **fields})


async def _item(db, workspace, repository, key, *, instance=None):
    item = WorkItem(
        project_id=workspace, source_type="github", source_instance=instance or f"acme/{repository.name}-{workspace}",
        source_key=key, source_url=f"{repository.remote_url}/issues/{key.lstrip('#')}",
        title=f"Item of {repository.name}", description="Cause: The lock was never released.")
    db.add(item)
    await db.flush()
    return item


def _row(repository, ticket="#7", kind="history"):
    return {"kind": kind, "repository": repository.id, "ticket": ticket}


async def _attach(db, workspace, rows, selected=None):
    ids = None if selected is None else [repository.id for repository in selected]
    await work_evidence.attach_work_evidence(db, object(), workspace, rows, repository_ids=ids)


async def test_the_same_number_names_a_different_item_in_each_repository(db, github):
    workspace = await add_workspace(db)
    api, web = await _repository(db, workspace, "api"), await _repository(db, workspace, "web")
    first, second = await _item(db, workspace, api, "7"), await _item(db, workspace, web, "#7")
    rows = [_row(api), _row(web), _row(api, "acme/api#7")]
    await _attach(db, workspace, rows, [api, web])
    assert [row["work_item_id"] for row in rows] == [first.id, second.id, first.id]
    assert [row["work_item_title"] for row in rows] == ["Item of api", "Item of web", "Item of api"]
    assert ["rationale" in row for row in rows] == [True, True, False]
    assert all("source_url" not in row for row in rows)
    github.assert_not_awaited()


async def test_an_unmatched_reference_is_read_from_github_once(db, github):
    workspace = await add_workspace(db)
    api, web = await _repository(db, workspace, "api"), await _repository(db, workspace, "web")
    await _item(db, workspace, web, "7")  # The same number in another repository is not a match.
    rows = [_row(api), _row(api, kind="decision"), _row(api, "acme/api#7")]
    await _attach(db, workspace, rows, [api, web])
    github.assert_awaited_once()
    assert github.await_args.args[2:] == (workspace, {("acme", "api", 7)})
    for row in rows:
        assert row["source_url"] == "https://github.com/acme/api/issues/7"
        assert row["work_item_title"] == "Stale cache" and "work_item_id" not in row
    assert [bool(row.get("rationale")) for row in rows] == [True, False, False]


async def test_an_ambiguous_reference_is_neither_guessed_nor_sent_to_github(db, github):
    workspace = await add_workspace(db)
    api = await _repository(db, workspace, "api")
    await _item(db, workspace, api, "7", instance=f"one-{workspace}")
    await _item(db, workspace, api, "#7", instance=f"two-{workspace}")
    rows = [_row(api)]
    await _attach(db, workspace, rows, [api])
    assert rows == [_row(api)]
    github.assert_not_awaited()


async def test_github_is_not_asked_without_a_selected_readable_repository(db, github):
    workspace = await add_workspace(db)
    api, web = await _repository(db, workspace, "api"), await _repository(db, workspace, "web")
    closed = await _repository(db, workspace, "closed", config_json=CLOSED)
    inactive = await _repository(db, workspace, "inactive", is_active=False)
    foreign = await _repository(db, await add_workspace(db), "foreign")
    refused = [closed, inactive, foreign]
    rows = [_row(repository) for repository in (web, *refused)]
    await _attach(db, workspace, rows, [api, *refused])
    assert rows == [_row(repository) for repository in (web, *refused)]
    unselected = [_row(api)]
    await _attach(db, workspace, unselected)
    assert unselected == [_row(api)]
    github.assert_not_awaited()


async def test_an_item_of_another_workspace_is_never_a_match(db, github):
    workspace, other = await add_workspace(db), await add_workspace(db)
    api = await _repository(db, workspace, "api")
    await _item(db, other, api, "7")
    rows = [_row(api)]
    await _attach(db, workspace, rows)
    assert rows == [_row(api)]


@pytest.mark.parametrize("issue, expected", [
    ({**ISSUE, "title": "password: hunter2-example"}, {}),
    ({**ISSUE, "title": None}, {}),
    ({**ISSUE, "description": "Cause: stale.\npassword: hunter2-example"}, {"work_item_title": "Stale cache"}),
    ({**ISSUE, "description": None}, {"work_item_title": "Stale cache"}),
])
async def test_github_text_is_screened_like_a_work_item(db, github, issue, expected):
    workspace = await add_workspace(db)
    api = await _repository(db, workspace, "api")
    github.side_effect = None
    github.return_value = {("acme", "api", 7): issue}
    rows = [_row(api)]
    await _attach(db, workspace, rows, [api])
    assert rows == [{**_row(api), "source_url": "https://github.com/acme/api/issues/7", **expected}]


async def test_a_missing_or_failed_github_answer_adds_nothing(db, github, caplog):
    workspace = await add_workspace(db)
    api = await _repository(db, workspace, "api")
    rows = [_row(api)]
    github.side_effect = None
    github.return_value = {("acme", "other", 7): ISSUE}
    await _attach(db, workspace, rows, [api])
    github.side_effect = RuntimeError("private detail")
    await _attach(db, workspace, rows, [api])
    assert rows == [_row(api)]
    assert "private detail" not in caplog.text


async def test_the_number_of_github_targets_is_bounded(db, github, monkeypatch):
    monkeypatch.setattr(work_evidence, "MAX_REMOTE_TARGETS", 2)
    workspace = await add_workspace(db)
    api = await _repository(db, workspace, "api")
    rows = [_row(api, ticket) for ticket in ("#1", "#2", "#3", "acme/api#1")]
    await _attach(db, workspace, rows, [api])
    assert github.await_args.args[3] == {("acme", "api", 1), ("acme", "api", 2)}
    assert ["source_url" in row for row in rows] == [True, True, False, True]
