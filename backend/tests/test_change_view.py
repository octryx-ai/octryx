"""A run's change view shows recorded revisions of authorized repositories only, and says what it cannot prove."""

from __future__ import annotations

import json
import shutil

import pytest

from app.models import User
from app.services.workflow_runs.change_view import change_view, change_view_repositories
from app.services.workflow_runs.records import WorkflowRunError
from tests.change_view_support import checkout, commit, device_change, git, repository, workflow_run
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider
from tests.phased_workflow_fixtures import admin_user, requester_workspace

PATH = "acme/service"
PATCH = ("diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n")


@pytest.fixture
def managed(tmp_path, monkeypatch):
    async def hosts(db, run, provider, repo_args):
        return {"github.com"}

    folder = (tmp_path / "workspaces").resolve()
    folder.mkdir()
    monkeypatch.setenv("OCTRYX_SESSION_WORKSPACE_BASE_DIR", str(folder))
    monkeypatch.setattr("app.services.workflow_runs.repository_root.connection_hosts", hosts)
    return folder


async def _member(db) -> tuple[User, str]:
    project_id = await requester_workspace(db, await admin_user(db))
    return await db.get(User, await seed_member(db, workspace_id=project_id, role="member")), project_id


async def _view(db, run, user, *records, **options) -> dict:
    return await change_view(db, run.id, user, repository_ids=[record.id for record in records], **options)


async def _refusal(awaitable) -> tuple[str, int]:
    with pytest.raises(WorkflowRunError) as refused:
        await awaitable
    return refused.value.code, refused.value.status_code


@pytest.mark.asyncio
async def test_pushed_commits_are_read_without_secrets_or_server_paths(db, managed):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    root, base = checkout(managed, PATH, {"app.py": "one\ntwo\nthree\n", "old.py": "gone\n",
                                          "settings.yaml": "host: db\npassword: first-value\n"})
    head = commit(root, {"app.py": "one\nTWO\nthree\n", "old.py": None, "new.py": "x = 1\n",
                         "settings.yaml": "host: db\npassword: second-value\n", ".env": "PLAIN=visible-value\n",
                         "logo.png": bytes(range(256))})
    commit(root, {"later.py": "never shown\n"})  # the branch moved on: the recorded head decides
    git(root, "config", "diff.noprefix", "true")
    git(root, "config", "diff.external", "false")
    run = await workflow_run(db, user.id, project_id, PATH, local_path=str(root), base_sha=base, head_sha=head)

    view = await _view(db, run, user, record)

    entry = view["checkouts"][0]
    assert (entry["state"], entry["source"], entry["base"], entry["head"]) == ("available", "commits", base, head)
    assert entry["uncertainties"] == [] and view["complete"] is True
    files = {item["new_path"] or item["old_path"]: item for item in entry["files"]}
    assert set(files) == {"app.py", "old.py", "new.py", "settings.yaml", ".env", "logo.png"}
    assert (files["old.py"]["status"], files["new.py"]["status"]) == ("deleted", "added")
    assert (files["app.py"]["additions"], files["app.py"]["deletions"]) == (1, 1)
    assert [(line["kind"], line["old"], line["new"], line["text"]) for line in files["app.py"]["hunks"][0]["lines"]] \
        == [("context", 1, 1, "one"), ("removed", 2, None, "two"), ("added", None, 2, "TWO"),
            ("context", 3, 3, "three")]
    assert files[".env"]["withheld"] == "sensitive_path" and files["logo.png"]["withheld"] == "binary"
    text = json.dumps(view)
    for hidden in ("first-value", "second-value", "visible-value", "never shown", str(managed)):
        assert hidden not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["commits", "device_patch"])
async def test_a_git_heading_shows_no_secret(db, managed, source):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    key = "QUJD" * 16  # shaped like the one line of a short key, and none
    begin, end = ("-----" + word + " PRIVATE KEY-----" for word in ("BEGIN", "END"))
    notes = f"{begin}\n{key}\n{end}\n1.\n2.\n3.\n4.\n5.\n"
    settings = "password: several plain words\n#1\n#2\n#3\n#4\n#5\n"
    root, base = checkout(managed, PATH, {"notes.txt": notes, "settings.yaml": settings})
    head = commit(root, {"notes.txt": notes.replace("5.", "6."), "settings.yaml": settings.replace("#5", "#6")})
    patch = git(root, "diff", base, head)
    assert f"@@ {key}" in patch and "@@ password: several plain words" in patch
    recorded = ({"local_path": str(root), "head_sha": head} if source == "commits"
                else {"device_change": device_change(base, patch)})
    run = await workflow_run(db, user.id, project_id, PATH, base_sha=base, **recorded)

    view = await _view(db, run, user, record)

    entry = view["checkouts"][0]
    assert entry["source"] == source
    assert [file["hunks"][0]["heading"] for file in entry["files"]] == ["[redacted]", "password: [redacted]"]
    text = json.dumps(view)
    assert not any(hidden in text for hidden in (key[:16], "several", "plain", "words"))


@pytest.mark.asyncio
async def test_a_device_patch_stands_in_only_while_it_says_so(db, managed):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    root, base = checkout(managed, PATH, {"app.py": "one\ntwo\nthree\n"})
    run = await workflow_run(db, user.id, project_id, PATH, base_sha=base, device_change=device_change(base, PATCH))
    entry = (await _view(db, run, user, record))["checkouts"][0]
    assert (entry["source"], entry["base"], entry["head"]) == ("device_patch", base, None)
    assert entry["uncertainties"] == ["reported_by_device", "head_commit_not_recorded"]
    assert entry["files"][0]["hunks"][0]["lines"][2]["text"] == "TWO"

    head = commit(root, {"app.py": "one\nTWO\nthree\n"})
    run.context = {**run.context, "head_sha": head, "local_path": str(root)}
    entry = (await _view(db, run, user, record))["checkouts"][0]
    assert (entry["source"], entry["uncertainties"]) == ("commits", [])  # the same tree as the pushed commit

    run.context = {**run.context, "device_change": device_change(base, PATCH.replace("TWO", "2"))}
    entry = (await _view(db, run, user, record))["checkouts"][0]
    assert (entry["source"], entry["uncertainties"]) == ("commits", ["device_patch_differs_from_head"])

    shutil.rmtree(root)
    entry = (await _view(db, run, user, record))["checkouts"][0]
    assert (entry["source"], entry["head"], entry["recorded_head"]) == ("device_patch", None, head)
    assert "not_verified_against_recorded_head" in entry["uncertainties"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("change", "reason"), [
    ({"truncated": True}, "device_patch_truncated"),
    ({"base_unavailable": True}, "device_patch_other_base"),
    ({"base": "b" * 40}, "device_patch_other_base"),
    ({"patch": "not a diff"}, "device_patch_unreadable"),
    (None, "change_not_recorded"),
])
async def test_an_unproven_device_change_is_unavailable(db, managed, change, reason):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    recorded = {} if change is None else {"device_change": {**device_change("a" * 40, PATCH), **change}}
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40, **recorded)
    entry = (await _view(db, run, user, record))["checkouts"][0]
    assert (entry["state"], entry["reason"], entry["files"]) == ("unavailable", reason, [])


@pytest.mark.asyncio
async def test_a_working_copy_that_is_not_provably_the_runs_is_never_read(db, managed, tmp_path):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    root, base = checkout(managed, PATH, {"app.py": "one\n"})
    head = commit(root, {"app.py": "two\n"})
    outside = tmp_path / "outside"
    shutil.copytree(root, outside)
    linked = managed / "session" / "linked"
    linked.mkdir()
    (linked / ".git").write_text(f"gitdir: {root / '.git'}\n")
    foreign, _sha = checkout(managed, "acme/other", {"app.py": "one\n"})
    for folder in (outside, linked, foreign, managed / "gone"):
        run = await workflow_run(db, user.id, project_id, PATH, local_path=str(folder), base_sha=base, head_sha=head)
        entry = (await _view(db, run, user, record))["checkouts"][0]
        assert (entry["state"], entry["reason"]) == ("unavailable", "working_copy_unavailable"), folder


@pytest.mark.asyncio
async def test_only_recorded_commits_in_order_are_compared(db, managed):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    root, base = checkout(managed, PATH, {"app.py": "one\n"})
    head = commit(root, {"app.py": "two\n"})
    for base_sha, head_sha, reason in ((base, "main", "head_not_a_commit_id"), ("main", head, "base_not_recorded"),
                                       (base, "c" * 40, "head_commit_missing"), ("c" * 40, head, "base_commit_missing"),
                                       (head, base, "head_not_descended_from_base")):
        run = await workflow_run(db, user.id, project_id, PATH, local_path=str(root), base_sha=base_sha,
                                 head_sha=head_sha)
        entry = (await _view(db, run, user, record))["checkouts"][0]
        assert (entry["state"], entry["reason"]) == ("unavailable", reason)


@pytest.mark.asyncio
async def test_repositories_are_named_and_authorized_one_by_one(db, managed):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    closed = await repository(db, project_id, "acme/closed", read=False)
    unrelated = await repository(db, project_id, "acme/unrelated")
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40)
    closed_run = await workflow_run(db, user.id, project_id, "acme/closed", base_sha="a" * 40)

    assert await _refusal(_view(db, run, user)) == ("repository_ids_required", 422)
    assert await _refusal(change_view(db, run.id, user, repository_ids=record.id)) == ("repository_ids_invalid", 422)
    unknown = ("unknown_repository", 404)
    assert await _refusal(_view(db, run, user, record, unrelated)) == unknown  # never a view without the refused one
    assert await _refusal(_view(db, closed_run, user, closed)) == unknown
    assert await _refusal(change_view(db, run.id, user, repository_ids=["no-such-id"])) == unknown
    assert (await change_view_repositories(db, closed_run.id, user))["repositories"] == []

    outsider = await db.get(User, await seed_outsider(db))
    assert await _refusal(_view(db, run, outsider, record)) == ("unknown_run", 404)
    assert await _refusal(change_view_repositories(db, run.id, outsider)) == ("unknown_run", 404)


@pytest.mark.asyncio
async def test_sub_runs_add_their_repositories_but_never_a_foreign_one(db, managed):
    user, project_id = await _member(db)
    foreign_project = await requester_workspace(db, await admin_user(db))
    first, second = await repository(db, project_id, PATH), await repository(db, project_id, "acme/web")
    foreign = await repository(db, foreign_project, "acme/hidden")
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40,
                             device_change=device_change("a" * 40, PATCH))
    child = await workflow_run(db, user.id, project_id, "acme/web", parent=run, base_sha="b" * 40,
                               device_change=device_change("b" * 40, PATCH))
    await workflow_run(db, (await admin_user(db)).id, foreign_project, "acme/hidden", parent=run, base_sha="c" * 40)

    listed = (await change_view_repositories(db, run.id, user))["repositories"]
    assert {item["repository_id"] for item in listed} == {first.id, second.id}
    entries = (await _view(db, run, user, first, second))["checkouts"]
    assert [(entry["repository_id"], entry["run_id"], entry["base"]) for entry in entries] == [
        (first.id, run.id, "a" * 40), (second.id, child.id, "b" * 40)]
    assert await _refusal(_view(db, run, user, foreign)) == ("unknown_repository", 404)


@pytest.mark.asyncio
async def test_a_view_is_bound_to_its_revision(db, managed):
    user, project_id = await _member(db)
    record = await repository(db, project_id, PATH)
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40,
                             device_change=device_change("a" * 40, PATCH))
    revision = (await _view(db, run, user, record))["revision"]
    assert (await _view(db, run, user, record, expected_revision=revision))["revision"] == revision
    run.context = {**run.context, "device_change": device_change("a" * 40, PATCH.replace("TWO", "2"))}
    assert await _refusal(_view(db, run, user, record, expected_revision=revision)) == ("change_view_stale", 409)


@pytest.mark.asyncio
async def test_a_checkout_revision_ignores_the_selection_but_not_its_own_patch(db, managed):
    user, project_id = await _member(db)
    first, second = await repository(db, project_id, PATH), await repository(db, project_id, "acme/web")
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40,
                             device_change=device_change("a" * 40, PATCH))
    await workflow_run(db, user.id, project_id, "acme/web", parent=run, base_sha="b" * 40,
                       device_change=device_change("b" * 40, PATCH))
    both, alone = await _view(db, run, user, first, second), await _view(db, run, user, first)
    assert both["revision"] != alone["revision"]
    assert both["checkouts"][0]["revision"] == alone["checkouts"][0]["revision"]
    assert both["checkouts"][0]["revision"] != both["checkouts"][1]["revision"]

    run.context = {**run.context, "device_change": device_change("a" * 40, PATCH.replace("TWO", "2"))}
    moved = await _view(db, run, user, first, second)
    assert moved["checkouts"][0]["base"] == both["checkouts"][0]["base"]
    assert moved["checkouts"][0]["revision"] != both["checkouts"][0]["revision"]
    assert moved["checkouts"][1]["revision"] == both["checkouts"][1]["revision"]


@pytest.mark.asyncio
async def test_new_readable_repository_invalidates_even_an_unchanged_selection(db):
    user, project_id = await _member(db)
    first = await repository(db, project_id, PATH)
    second = await repository(db, project_id, "team/client")
    run = await workflow_run(db, user.id, project_id, PATH, base_sha="a" * 40)
    original = await _view(db, run, user, first)
    await workflow_run(db, user.id, project_id, "team/client", parent=run, base_sha="b" * 40)

    stale = _view(db, run, user, first, expected_revision=original["revision"])
    assert await _refusal(stale) == ("change_view_stale", 409)
    subset = await _view(db, run, user, first)
    assert subset["repository_count"] == 2
    assert [entry["repository_id"] for entry in subset["checkouts"]] == [first.id]
    assert (await _view(db, run, user, first, second))["repository_count"] == 2
