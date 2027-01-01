"""Exercise the SDK and the workspace queries together. No network calls are expected."""

from unittest.mock import AsyncMock

import pytest
from octryx_code_intelligence.change_evidence import history_insights

from app.models import WorkItem
from app.services.code_intelligence import work_evidence
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace


@pytest.mark.asyncio
async def test_commit_references_resolve_to_their_own_sources(db, monkeypatch):
    workspace = await add_workspace(db)
    monkeypatch.setattr(work_evidence, "work_scope_project_ids", AsyncMock(return_value={workspace}))
    remote = AsyncMock(return_value={})
    monkeypatch.setattr("app.connector_packs.github.issue_evidence.read", remote)
    repos = [await add_repository(db, workspace, name, provider="github", remote_url=f"https://github.com/team/{name}")
             for name in ("server", "client")]
    sources = [
        ("github", "#17", "https://github.com/team/server/issues/17"),
        ("github", "#17", "https://github.com/team/client/issues/17"),
        ("jira", "DEV-31", "https://tracker.example.org/browse/DEV-31"),
        ("servicenow", "INC0012345", "https://support.example.org/incident.do"),
    ]
    items = [
        WorkItem(project_id=workspace, source_type=kind, source_instance=f"{workspace}-{index}",
                 source_key=key, source_url=url, title=f"Case {index}",
                 description=f"Cause: An expired cache entry in component {index}.")
        for index, (kind, key, url) in enumerate(sources)
    ]
    db.add_all(items)
    await db.flush()
    revision = "a" * 40
    rows = history_insights((repos[0].id, revision, "main.py"), [
        {"commit": revision, "subject": "Fix #17, team/client#17, DEV-31 and INC0012345"},
    ])
    await work_evidence.attach_work_evidence(db, object(), workspace, rows, repository_ids=[r.id for r in repos])
    cases = {row["ticket"]: row for row in rows if row["kind"] == "history"}
    for index, key in enumerate(("#17", "team/client#17", "DEV-31", "INC0012345")):
        assert cases[key]["work_item_id"] == items[index].id
        assert cases[key]["rationale"][0]["quote"].endswith(f"component {index}.")
    remote.assert_not_awaited()


@pytest.mark.asyncio
async def test_mirror_history_is_pinned_to_the_published_revision(tmp_path, monkeypatch):
    import subprocess
    from types import SimpleNamespace

    from app.services.code_intelligence import change_evidence, mirror

    monkeypatch.setattr(mirror, "mirror_root", lambda: tmp_path)
    root = tmp_path / "workspace" / "repo"
    root.mkdir(parents=True)
    repo = SimpleNamespace(id="repo", project_id="workspace", repo_root=str(root), provider="gitlab")

    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=root, text=True).strip()

    git("init", "-q")
    for number in (17, 18):
        (root / "main.py").write_text(str(number))
        git("add", "main.py")
        git("commit", "-qm", f"Fix #{number}")
        if number == 17:
            published = git("rev-parse", "HEAD")
    location = ("repo", published, "main.py")
    rows = await change_evidence._commits({"repo": repo}, location)
    assert rows and rows[0]["references"] == ["#17"]
    repo.repo_root = str(tmp_path)
    assert await change_evidence._commits({"repo": repo}, location) is None
