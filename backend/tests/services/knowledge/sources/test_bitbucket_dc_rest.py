"""Data Center OIDC reads stay on one host and commit."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from app.services.knowledge.sources.sync import git_datacenter_rest as rest
from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.git_clone import GitCloneReader
from app.services.knowledge.sources.sync.git_config import GitScope, validate_git_scope
from app.services.knowledge.sources.sync.git_repository import GitRepositoryConnector

BASE = "https://git.example.org/bitbucket"
SHA = "a" * 40


def connector(monkeypatch, handler):
    monkeypatch.setenv("OCTRYX_BITBUCKET_DC_OIDC_REST", "true")
    monkeypatch.delenv("OCTRYX_BITBUCKET_DC_GITLEAKS", raising=False)
    monkeypatch.setattr(rest, "access_token", AsyncMock(return_value="test"))
    monkeypatch.setattr(rest, "invalidate", Mock())
    monkeypatch.setattr(rest, "egress_transport", lambda kind: httpx.MockTransport(handler))
    scope = GitScope.load(validate_git_scope(
        repository_url=BASE + "/projects/TEAM/repos/demo", datacenter_base=BASE,
        ref="main", include_globs=["**/*.md"],
    ))
    return GitRepositoryConnector(scope, clone=GitCloneReader(credential=SimpleNamespace(oidc=object())))


@pytest.mark.asyncio
async def test_rest(monkeypatch):
    calls = []

    def handler(req):
        assert req.headers["Authorization"] == "Bearer test"
        assert str(req.url).startswith(BASE + "/rest/api/1.0/projects/TEAM/repos/demo/")
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(401)
        if req.url.path.endswith("/commits/main"):
            return httpx.Response(200, json={"id": SHA})
        assert req.url.params["at"] == SHA
        if req.url.path.endswith("/files"):
            if req.url.params["start"] == "0":
                return httpx.Response(200, json=dict(values=["x.py","b.md"], isLastPage=False, nextPageStart=7))
            assert req.url.params["start"] == "7"
            return httpx.Response(200, json=dict(values=["a.md"], isLastPage=True))
        assert req.url.path.endswith(("/raw/a.md", "/raw/b.md"))
        return httpx.Response(200, content=b"hello")

    sync = connector(monkeypatch, handler)
    page = await sync.list_items(None, limit=1)
    assert page.next_token
    await sync.list_items(page.next_token, limit=2)
    assert sync.item_paths == ("a.md", "b.md") and sync.commit == SHA
    assert len(calls) == 6
    rest.invalidate.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("page", [
    dict(values=["a.md"], isLastPage=False, nextPageStart=0),
    dict(values=["a.md","a.md"], isLastPage=True),
    dict(values=["a.md"], size=2, isLastPage=True), {},
])
async def test_failed_listing(monkeypatch, page):
    def handler(req):
        return httpx.Response(200, json=page if req.url.path.endswith("/files") else {"id": SHA})

    sync = connector(monkeypatch, handler)
    with pytest.raises(ConnectorError):
        await sync.list_items(None, limit=10)
    assert sync.commit is None


def test_scan_failure_and_sensitive_values(tmp_path):
    from app.services.knowledge.sources.sync.git_rest_scan import scan
    from app.services.knowledge.sources.sync.git_snapshot import SnapshotEntry

    missing = str(tmp_path / "missing")
    entries = [SnapshotEntry("secret.md", None, b"hidden"), SnapshotEntry("a.md", None, b"password = test")]
    assert all(e.skip and not e.data for e in scan(missing, entries))
    with pytest.raises(ConnectorError):
        scan(missing, [SnapshotEntry("a.md", None, b"visible")])


def test_git_token_precedence(monkeypatch):
    monkeypatch.setenv("OCTRYX_BITBUCKET_DC_OIDC_REST", "true")
    assert not rest.use_rest(GitCloneReader(credential=SimpleNamespace(oidc=object()), git_token="test"))


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [302, 403, 503])
async def test_raw_failure_never_publishes_partial_tree(monkeypatch, status):
    def handler(req):
        assert req.url.host == "git.example.org"
        if req.url.path.endswith("/commits/main"):
            return httpx.Response(200, json={"id": SHA})
        if req.url.path.endswith("/files"):
            return httpx.Response(200, json=dict(values=["a.md", "b.md"], isLastPage=True))
        if req.url.path.endswith("/a.md"):
            return httpx.Response(200, content=b"hello")
        return httpx.Response(status, headers={"Location": "https://other.example.org/"})

    sync = connector(monkeypatch, handler)
    with pytest.raises(ConnectorError):
        await sync.list_items(None, limit=10)
    assert sync.commit is None and not sync.item_paths


@pytest.mark.asyncio
async def test_interrupted_multipage_resume_stays_on_original_commit(monkeypatch):
    interrupt = False
    heads = []

    def handler(req):
        if req.url.path.endswith("/commits/main"):
            heads.append(True)
            return httpx.Response(200, json={"id": SHA if len(heads) == 1 else "b" * 40})
        assert req.url.params["at"] == SHA
        if req.url.path.endswith("/files"):
            if req.url.params["start"] == "0":
                return httpx.Response(200, json=dict(values=["a.md"], isLastPage=False, nextPageStart=7))
            if interrupt:
                return httpx.Response(503)
            return httpx.Response(200, json=dict(values=["b.md"], isLastPage=True))
        return httpx.Response(200, content=b"text")

    first = await connector(monkeypatch, handler).list_items(None, limit=1)
    assert first.next_token
    interrupt = True
    failed = connector(monkeypatch, handler)
    with pytest.raises(ConnectorError):
        await failed.list_items(first.next_token, limit=1)
    assert failed.commit is None and not failed.item_paths
    interrupt = False
    resumed = connector(monkeypatch, handler)
    last = await resumed.list_items(first.next_token, limit=1)
    assert not last.next_token and resumed.commit == SHA and len(heads) == 1
    assert len(first.items) == len(last.items) == 1
    assert first.items[0].external_id != last.items[0].external_id
