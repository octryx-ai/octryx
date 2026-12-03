from __future__ import annotations

import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "deployment" / "demo"))
import fake_github  # noqa: E402

from app.tools.connectors.github_pr_comments import comments_since  # noqa: E402


@pytest.fixture
def demo_github(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake_github.make_handler(store := fake_github.Store(
        tmp_path, "http://127.0.0.1/api/v3")))
    store.base_url = f"http://127.0.0.1:{server.server_address[1]}/api/v3"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    store.create_repo("demo", "demo-shop", {"README.md": "# Demo Shop\n"})
    for number in (1, 2):
        store.state["pulls"].append({"owner": "demo", "repo": "demo-shop", "number": number, "state": "open",
                                     "title": f"Change {number}", "head": f"feature/{number}", "base": "main",
                                     "created_at": fake_github.now(), "updated_at": fake_github.now()})
    store.save()
    yield store
    server.shutdown()


async def test_the_review_bots_poll_reads_the_reviews_of_every_reviewed_pull_request(demo_github):
    base = f"{demo_github.base_url}/repos/demo/demo-shop"
    async with httpx.AsyncClient() as client:
        for number in (1, 2):
            posted = await client.post(f"{base}/pulls/{number}/reviews", json={"body": f"Review of {number}",
                                                                               "commit_id": "abc"})
            assert posted.status_code == 200

        async def http(method, url, *, headers, params):
            answer = await client.request(method, url, headers=headers, params=params)
            answer.raise_for_status()
            return answer.json()

        found = await comments_since(http, {}, base, "2000-01-01T00:00:00Z", {"1", "2"}, reviewed={"1", "2"})
    reviews = [(item["pr"], item["body"]) for item in found if item.get("review")]
    assert sorted(reviews) == [("1", "Review of 1"), ("2", "Review of 2")]
