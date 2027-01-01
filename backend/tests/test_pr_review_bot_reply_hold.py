"""PR review bot: an emergency stop holds every command answer at write time; a held command recovers once."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import pytest

from app.models import SafeModeState, UserLinkedAccount
from app.services.pr_review_bot import bot_state, commands, comment_poll
from app.services.pr_review_bot.comment_events import CommentEvent
from app.services.pr_review_bot.settings import BotSettings, store_settings
from app.services.pr_review_bot.starter import StartOutcome
from tests.phased_workflow_fixtures import admin_user
from tests.pr_review_bot_flow_support import _payload, _workspace
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_pr_review_bot_commands import _comment, json_head
from tests.test_pr_review_bot_explain_ignore import _reviewed

pytestmark = pytest.mark.usefixtures("scripted_pool")
CURSOR = "2026-11-17T19:00:00+00:00"


async def _stop(db, project_id: str | None) -> SafeModeState:
    state = SafeModeState(project_id=project_id, state="active", reason="incident", block_new_runs=True)
    db.add(state)
    await db.commit()
    return state


async def _lift(db, state: SafeModeState) -> None:
    state.state = "inactive"
    await db.commit()


@pytest.fixture
def remote(monkeypatch):
    # ``on_permission`` runs after the command is claimed: a stop that arrives between the claim and the write.
    seen = {"head": json_head(), "comments": [], "posts": [], "lists": 0, "on_permission": None, "in_transaction": []}

    async def tools(tool, arguments, context):
        if tool == "list_github_pull_request_heads":
            seen["lists"] += 1
            if "permissions_for" in arguments and seen["on_permission"]:
                arrives, seen["on_permission"] = seen["on_permission"], None
                await arrives()
            return {"pull_requests": [seen["head"]], "comments": seen["comments"],
                    "permissions": {login: "write" for login in arguments.get("permissions_for") or []}}
        seen["in_transaction"].append(context.db.in_transaction())
        seen["posts"].append(arguments)
        return {"status": "posted"}

    monkeypatch.setattr("app.tools.registry.execute_tool_with_plugins", tools)
    return seen


async def _ready(db, trigger: str = "sync"):
    project_id, record, _hook = await _workspace(db, trigger=trigger)
    owner = await admin_user(db)
    db.add(UserLinkedAccount(user_id=owner.id, platform="github", username="octryx-ai"))
    bot_state.set_cursor(record, CURSOR)
    await db.commit()
    return project_id, record, owner


@pytest.mark.parametrize("scope", ["platform", "workspace"])
async def test_a_command_during_a_stop_waits_and_is_answered_once_after_it(db, remote, scope):
    project_id, record, owner = await _ready(db)
    remote["comments"] = [_comment("c1", "octryx-ai", "@octryx pause"), _comment("c2", "stranger", "@octryx help")]
    stop = await _stop(db, project_id if scope == "workspace" else None)
    assert await comment_poll.poll_comments(db, record, owner.id) == {"held": 2}
    assert remote["posts"] == [] and remote["lists"] == 1  # the read goes on
    assert bot_state.cursor(record) == CURSOR and not bot_state.was_handled(record, "c1")

    await _lift(db, stop)
    assert await comment_poll.poll_comments(db, record, owner.id) == {"pause": 1, "refused": 1}
    assert len(remote["posts"]) == 2 and bot_state.cursor(record) != CURSOR
    assert await comment_poll.poll_comments(db, record, owner.id) == {"seen": 2}
    assert len(remote["posts"]) == 2


async def test_a_stop_of_another_workspace_holds_nothing_and_the_connection_is_free_while_posting(db, remote):
    _project_id, record, owner = await _ready(db)
    other, _record, _hook = await _workspace(db)
    await _stop(db, other)
    remote["comments"] = [_comment("c1", "octryx-ai", "@octryx pause")]
    assert await comment_poll.poll_comments(db, record, owner.id) == {"pause": 1}
    assert remote["in_transaction"] == [False]


async def test_a_stop_after_the_claim_holds_the_write_visibly_and_never_repeats_the_command(db, remote, caplog):
    project_id, record, owner = await _ready(db)
    stops = []

    async def arrives():
        stops.append(await _stop(db, project_id))

    remote["on_permission"] = arrives
    remote["comments"] = [_comment("c1", "octryx-ai", "@octryx pause")]
    with caplog.at_level(logging.WARNING, logger="app.services.pr_review_bot.reply_hold"):
        assert await comment_poll.poll_comments(db, record, owner.id) == {"pause": 1}
    assert remote["posts"] == [] and bot_state.is_paused(record, "42")
    assert "pr_review_bot.reply_held" in caplog.text and "emergency_stop" in caplog.text
    await _lift(db, stops[0])
    assert await comment_poll.poll_comments(db, record, owner.id) == {"seen": 1}
    assert remote["posts"] == []


async def test_a_webhook_only_repository_keeps_the_pause_and_holds_the_answer(db, remote):
    project_id, record, owner = await _ready(db, trigger="webhook")
    await _stop(db, project_id)
    event = CommentEvent("github:acme/pay", "42", "c1", "octryx-ai", "@octryx pause")
    heads = comment_poll._heads("github:acme/pay", {"pull_requests": [remote["head"]]})
    assert await comment_poll.act_on(db, record, owner.id, [event], heads) == {"pause": 1}
    assert remote["posts"] == [] and bot_state.is_paused(record, "42")


async def test_a_fix_whose_announcement_is_held_starts_nothing_and_starts_once_after_the_stop(
        db, monkeypatch, tmp_path, remote):
    from app.tools.connectors.github_pr_review import _head

    project_id, record, _run, head, owner, _tools = await _reviewed(db, monkeypatch, tmp_path)
    store_settings(record, BotSettings("both", (), fix_runs=True))
    bot_state.set_cursor(record, CURSOR)
    await db.commit()
    remote["posts"].clear()  # the review's own reads
    spawned, stops = [], []
    monkeypatch.setattr(commands, "spawn", lambda coroutine: spawned.append(coroutine.close()))

    async def arrives():
        stops.append(await _stop(db, project_id))

    remote.update(head=_head(_payload(head)["pull_request"]), on_permission=arrives,
                  comments=[_comment("c1", "octryx-ai", "@octryx fix", inline=True, in_reply_to="4711")])
    assert await comment_poll.poll_comments(db, record, owner.id) == {"held": 1}
    assert spawned == [] and remote["posts"] == [] and bot_state.cursor(record) == CURSOR
    await _lift(db, stops[0])
    assert await comment_poll.poll_comments(db, record, owner.id) == {"fix": 1}
    assert await comment_poll.poll_comments(db, record, owner.id) == {"seen": 1}
    assert len(spawned) == 1 and len(remote["posts"]) == 1


async def _webhook_reviewed(db, monkeypatch, tmp_path, remote):
    from app.tools.connectors.github_pr_review import _head

    project_id, record, run, head, owner, _tools = await _reviewed(db, monkeypatch, tmp_path)
    store_settings(record, BotSettings("webhook", (), fix_runs=True))
    await db.commit()
    remote["posts"].clear()
    remote["head"] = _head(_payload(head)["pull_request"])
    return project_id, record, run, owner


def _no_starts(monkeypatch) -> list:
    started = []

    async def start_review(*_args, **_kwargs):
        started.append("review")
        return StartOutcome("started", run_id="run-1")

    monkeypatch.setattr("app.services.pr_review_bot.starter.start_review", start_review)
    monkeypatch.setattr(commands, "spawn", lambda coroutine: started.append(coroutine.close()))
    return started


async def _deliver(db, record, owner, remote, body: str, ident: str = "c1") -> dict[str, int]:
    event = CommentEvent("github:acme/pay", "42", ident, "octryx-ai", body, in_reply_to="4711", inline=True)
    heads = comment_poll._heads("github:acme/pay", {"pull_requests": [remote["head"]]})
    return await comment_poll.act_on(db, record, owner.id, [event], heads)


@pytest.mark.parametrize("scope", ["platform", "workspace"])
@pytest.mark.parametrize("words", ["review full", "fix", "write tests", "explain why", "ignore noise", "resume",
                                   "help"])
async def test_a_webhook_only_command_during_a_stop_does_nothing_and_says_held(
        db, monkeypatch, tmp_path, remote, caplog, scope, words):
    project_id, record, run, owner = await _webhook_reviewed(db, monkeypatch, tmp_path, remote)
    bot_state.set_paused(record, "42", True)
    started = _no_starts(monkeypatch)
    stop = await _stop(db, project_id if scope == "workspace" else None)
    with caplog.at_level(logging.WARNING, logger="app.services.pr_review_bot.reply_hold"):
        assert await _deliver(db, record, owner, remote, f"@octryx {words}") == {"held": 1}
    assert "pr_review_bot.command_held" in caplog.text and "emergency_stop" in caplog.text
    await db.refresh(run)
    assert started == [] and remote["posts"] == [] and bot_state.is_paused(record, "42")
    assert [item["id"] for item in run.context["pr_review"]["open_findings"]] == ["F1"]

    # The delivery was claimed: a redelivery after the stop never acts on it; a new comment does.
    await _lift(db, stop)
    assert await _deliver(db, record, owner, remote, f"@octryx {words}") == {"seen": 1}
    assert started == [] and remote["posts"] == []
    assert "held" not in await _deliver(db, record, owner, remote, f"@octryx {words}", "c2")


async def test_a_polled_review_stopped_after_its_claim_starts_nothing_and_starts_once_after_the_stop(
        db, monkeypatch, remote):
    project_id, record, owner = await _ready(db)
    started, stops = _no_starts(monkeypatch), []

    async def arrives():
        stops.append(await _stop(db, project_id))

    remote.update(on_permission=arrives, comments=[_comment("c1", "octryx-ai", "@octryx review full")])
    assert await comment_poll.poll_comments(db, record, owner.id) == {"held": 1}
    assert started == [] and remote["posts"] == []
    await _lift(db, stops[0])
    assert await comment_poll.poll_comments(db, record, owner.id) == {"review full": 1}
    assert await comment_poll.poll_comments(db, record, owner.id) == {"seen": 1}
    assert started == ["review"]


@pytest.mark.parametrize("words", ["fix", "explain why"])
async def test_a_stop_before_the_background_start_starts_no_run(db, monkeypatch, tmp_path, remote, caplog, words):
    project_id, record, _run, owner = await _webhook_reviewed(db, monkeypatch, tmp_path, remote)
    spawned, started = [], []

    async def start(*_args, **_kwargs):
        started.append(words)

    @asynccontextmanager
    async def session():
        yield db

    monkeypatch.setattr(commands, "spawn", spawned.append)
    monkeypatch.setattr("app.services.pr_review_bot.fix.start_fix", start)
    monkeypatch.setattr("app.services.pr_review_bot.explain.start_explain", start)
    monkeypatch.setattr("app.db.async_session_factory", session)
    await _deliver(db, record, owner, remote, f"@octryx {words}")
    await _stop(db, project_id)
    with caplog.at_level(logging.WARNING, logger="app.services.pr_review_bot.reply_hold"):
        await spawned[0]
    assert started == [] and "pr_review_bot.command_held" in caplog.text
    assert bot_state.was_handled(record, "c1")
