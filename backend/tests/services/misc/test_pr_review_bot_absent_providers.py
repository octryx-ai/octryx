"""The review bot in a fresh interpreter with only some provider packages on disk: an absent one reads nothing."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]
PACKS = BACKEND / "app" / "connector_packs"
ALL = ("bitbucket", "github", "gitlab")

_PROBE = """
import json, sys
from pathlib import Path

import app.connector_registry as registry
registry.PACKS = Path(sys.argv[1])
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
registry.provider_modules.cache_clear()
import app.connector_packs as host
host.__path__ = [sys.argv[1]]

from app.services.pr_review_bot import ci_results, providers, render
from app.services.pr_review_bot.comment_events import comment_event, listed_comment
from app.services.pull_request_events import pull_request_event

REPO = {"full_name": "a/b"}
SERVER_REF = {"displayId": "f", "repository": {"slug": "b", "project": {"key": "a"}}}
pulls = {
    "github": ({"action": "opened", "repository": REPO, "pull_request": {"number": 1, "head": {"ref": "f"}}},
               {"X-GitHub-Event": "pull_request"}),
    "cloud": ({"repository": REPO, "pullrequest": {"id": 1, "source": {"branch": {"name": "f"}}}},
              {"X-Event-Key": "pullrequest:created"}),
    "server": ({"eventKey": "pr:opened", "pullRequest": {"id": 1, "fromRef": SERVER_REF, "toRef": SERVER_REF}}, {}),
    "gitlab": ({"object_kind": "merge_request", "project": {"path_with_namespace": "a/b"},
                "object_attributes": {"action": "open", "iid": 1, "source_branch": "f"}},
               {"X-Gitlab-Event": "Merge Request Hook"}),
}
comments = {
    "github": ({"action": "created", "repository": REPO, "issue": {"number": 1, "pull_request": {}},
                "comment": {"id": 2, "body": "x"}}, {"X-GitHub-Event": "issue_comment"}),
    "cloud": ({"repository": REPO, "pullrequest": {"id": 1}, "comment": {"id": 2, "content": {"raw": "x"}}},
              {"X-Event-Key": "pullrequest:comment_created"}),
    "server": ({"eventKey": "pr:comment:added", "pullRequest": {"id": 1, "toRef": SERVER_REF},
                "comment": {"id": 2, "text": "x"}}, {}),
    "gitlab": ({"object_kind": "note", "project": {"path_with_namespace": "a/b"}, "merge_request": {"iid": 1},
                "object_attributes": {"id": 2, "note": "x", "noteable_type": "MergeRequest"}},
               {"X-Gitlab-Event": "Note Hook"}),
}
keys = ("bitbucket", "github", "gitlab")
item = {"id": "2", "pr": "1", "body": "x"}
finding = {"fix": "y", "suggestion": "z"}
print("PROBE " + json.dumps({
    "pulls": sorted(name for name, call in pulls.items() if pull_request_event(*call) is not None),
    "comments": sorted(name for name, call in comments.items() if comment_event(*call) is not None),
    "listed": [key for key in keys if listed_comment(f"{key}:a/b", item) is not None],
    "tables": [sorted(table) for table in (providers.LIST_TOOLS, providers.POST_TOOLS, providers.CI_TOOLS)],
    "ci_unread": [key for key in keys if ci_results.ci_findings(key, {}).unread == providers.NO_PROVIDER],
    "mentions": [key for key in keys if providers.mention(key, "x") == "@x"],
    "bodies": {key: render._comment_body(finding, key) for key in keys},
}))
"""


@pytest.mark.parametrize("installed", [(), ("github",), ("bitbucket",), ("gitlab",), ALL])
def test_only_installed_providers_are_read_and_answered(tmp_path, installed):
    packs = tmp_path / "packs"
    packs.mkdir()
    shutil.copyfile(PACKS / "settings.py", packs / "settings.py")
    for key in installed:
        shutil.copytree(PACKS / key, packs / key, ignore=shutil.ignore_patterns("__pycache__"))
    done = run_python_probe(_PROBE, str(packs), cwd=BACKEND)
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(line for line in done.stdout.splitlines() if line.startswith("PROBE "))
    found = json.loads(line.removeprefix("PROBE "))
    calls = sorted(name for key in installed for name in (("cloud", "server") if key == "bitbucket" else (key,)))
    present = [key for key in ALL if key in installed]
    assert (found["pulls"], found["comments"], found["listed"]) == (calls, calls, present)
    assert found["tables"] == [present] * 3
    assert found["ci_unread"] == [key for key in ALL if key not in installed]
    assert found["mentions"] == [key for key in present if key != "bitbucket"]
    for key in ALL:
        block = {"github": "```suggestion", "gitlab": "```suggestion:-0+0"}.get(key) if key in installed else None
        expected = block or "Suggested change:\n\n```"
        assert found["bodies"][key].endswith(f"y\n\n{expected}\nz\n```"), found["bodies"][key]


def test_a_mixed_call_is_read_by_the_first_provider_that_claims_it():
    from app.services.pull_request_events import pull_request_event

    server = {"slug": "b", "project": {"key": "a"}}
    payload = {"eventKey": "pr:opened", "action": "closed",
               "pullRequest": {"id": 1, "fromRef": {"displayId": "f"}, "toRef": {"repository": server}}}
    assert pull_request_event(payload, {}).repository == "bitbucket:a/b"
    assert pull_request_event(payload, {"X-GitHub-Event": "pull_request"}) is None
