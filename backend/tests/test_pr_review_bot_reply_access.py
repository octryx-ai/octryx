"""PR review bot: access revoked after the poll stops the answer before it is sent; refusals to outsiders stay."""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import delete, update

from app.models import Project, ProjectUserRoleAssignment, User, UserLinkedAccount, UserProject
from app.services.pr_review_bot import bot_state, commands, comment_poll, fix_command
from app.services.pr_review_bot.bot_user import ensure_review_bot_user
from app.services.pr_review_bot.comment_events import CommentEvent
from app.services.pr_review_bot.settings import BotSettings, store_settings
from tests.pr_review_bot_flow_support import _payload, _workspace
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_pr_review_bot_commands import _comment
from tests.test_pr_review_bot_explain_ignore import _reviewed
from tests.test_pr_review_bot_reply_hold import CURSOR, remote  # noqa: F401 - fixture

pytestmark = pytest.mark.usefixtures("scripted_pool")


async def _ready(db):
    project_id, record, _hook = await _workspace(db, trigger="sync")
    member = User(id="reply-member", username="reply-member", email="reply-member@example.test", password_hash="x",
                  is_active=True)
    db.add(member)
    await db.flush()
    db.add_all([UserProject(user_id=member.id, project_id=project_id, role="member"),
                UserLinkedAccount(user_id=member.id, platform="github", username="octryx-ai")])
    bot = await ensure_review_bot_user(db, project_id)
    bot_state.set_cursor(record, CURSOR)
    await db.commit()
    return project_id, record, member.id, bot.id


async def _leave(db, user_id: str, project_id: str) -> None:
    for grant in (UserProject, ProjectUserRoleAssignment):
        await db.execute(delete(grant).where(grant.user_id == user_id, grant.project_id == project_id))


async def _revoke(db, what: str, project_id: str, member_id: str, bot_id: str) -> None:
    # Columns only: the loaded rows stay stale, as after another process's change.
    if what in ("member", "bot"):
        await _leave(db, member_id if what == "member" else bot_id, project_id)
    elif what == "identity":
        await db.execute(update(User).where(User.id == member_id).values(is_active=False)
                         .execution_options(synchronize_session=False))
    else:
        await db.execute(update(Project).where(Project.id == project_id).values(is_active=False)
                         .execution_options(synchronize_session=False))
    await db.commit()


@pytest.mark.parametrize("what", ["member", "identity", "bot", "workspace"])
async def test_access_revoked_after_the_poll_sends_no_answer(db, remote, caplog, what):  # noqa: F811
    project_id, record, member_id, bot_id = await _ready(db)

    async def arrives():
        await _revoke(db, what, project_id, member_id, bot_id)

    remote.update(on_permission=arrives, comments=[_comment("c1", "octryx-ai", "@octryx help")])
    with caplog.at_level(logging.WARNING, logger="app.services.pr_review_bot.reply_hold"):
        await comment_poll.poll_comments(db, record, bot_id)
    assert remote["on_permission"] is None and remote["posts"] == []
    assert "pr_review_bot.reply_denied" in caplog.text and "requester_access_revoked" in caplog.text


async def test_a_member_is_answered_and_an_outsider_after_them_still_gets_the_refusal(db, remote):  # noqa: F811
    project_id, record, member_id, bot_id = await _ready(db)
    remote["comments"] = [_comment("c1", "octryx-ai", "@octryx help")]
    assert await comment_poll.poll_comments(db, record, bot_id) == {"help": 1}
    await _leave(db, member_id, project_id)
    await db.commit()
    remote["comments"] = [_comment("c2", "octryx-ai", "@octryx help"), _comment("c3", "stranger", "@octryx help")]
    assert await comment_poll.poll_comments(db, record, bot_id) == {"refused": 2}
    assert len(remote["posts"]) == 3


async def test_a_fix_of_a_revoked_person_starts_no_run_and_announces_nothing(
        db, monkeypatch, tmp_path, remote):  # noqa: F811
    from app.tools.connectors.github_pr_review import _head

    _project_id, record, _run, head, owner, _tools = await _reviewed(db, monkeypatch, tmp_path)
    store_settings(record, BotSettings("both", (), fix_runs=True))
    bot = await ensure_review_bot_user(db, str(record.project_id))
    bot_state.set_cursor(record, CURSOR)
    await db.commit()
    remote["posts"].clear()
    spawned = []
    monkeypatch.setattr(commands, "spawn", lambda coroutine: spawned.append(coroutine.close()))

    async def arrives():
        await _revoke(db, "identity", str(record.project_id), owner.id, bot.id)

    remote.update(head=_head(_payload(head)["pull_request"]), on_permission=arrives,
                  comments=[_comment("c1", "octryx-ai", "@octryx fix", inline=True, in_reply_to="4711")])
    assert await comment_poll.poll_comments(db, record, bot.id) == {"denied": 1}
    assert spawned == [] and remote["posts"] == []


@pytest.mark.parametrize("revoked", [False, True])
async def test_a_failed_start_is_answered_only_while_the_person_has_access(db, remote, revoked):  # noqa: F811
    project_id, record, member_id, bot_id = await _ready(db)
    pr = comment_poll._heads("github:acme/pay", {"pull_requests": [remote["head"]]})["42"]
    event = CommentEvent("github:acme/pay", "42", "c1", "octryx-ai", "@octryx fix")
    if revoked:
        await _revoke(db, "member", project_id, member_id, bot_id)
    await fix_command._answer_failure(db, project_id, record.id, pr, event, "no seat", member_id)
    assert len(remote["posts"]) == (0 if revoked else 1)
