"""Bitbucket Server pull request reads address one repository and tolerate a commit without builds."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.tools.bitbucket_impl import _bitbucket_internal_network, server_pull_request_reads

CONTEXT = SimpleNamespace()


def _answer(monkeypatch, answer) -> list[str]:
    paths: list[str] = []

    async def get(context, path, *, params=None):
        assert context is CONTEXT
        paths.append(path)
        return answer

    monkeypatch.setattr(_bitbucket_internal_network, "_bitbucket_json_get", get)
    return paths


@pytest.mark.asyncio
async def test_the_pull_request_path_is_escaped(monkeypatch):
    paths = _answer(monkeypatch, {"id": 12})
    read = await server_pull_request_reads.read_server_pull_request(CONTEXT, project="A/B", repository="r s", number="12")
    assert read == {"id": 12}
    assert paths == ["/rest/api/1.0/projects/A%2FB/repos/r%20s/pull-requests/12"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("answer", "states"), [
    ({"values": [{"state": "SUCCESSFUL"}, {}]}, ["SUCCESSFUL", None]), ({"values": None}, []), (None, []),
])
async def test_build_states_keep_unknown_entries(monkeypatch, answer, states):
    paths = _answer(monkeypatch, answer)
    assert await server_pull_request_reads.read_server_build_states(CONTEXT, "a/b") == states
    assert paths == ["/rest/build-status/1.0/commits/a%2Fb"]
