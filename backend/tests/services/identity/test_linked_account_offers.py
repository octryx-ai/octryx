"""Linked accounts come from the installed packs: the full offer, its merge rules, and rows of an absent pack."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import Project, User, UserLinkedAccount
from app.models.runtime.secure_work import WorkItem
from app.services.linked_accounts import assignment, contract, resolution, store
from app.services.linked_accounts.contract import PLATFORMS, LinkedAccountError, normalized_identifier
from app.services.linked_accounts.offer import USERNAME, EmailLookup, Platform, composed
from tests.policy_engine_support import make_user

UUID = "5b10ac8d-82e0-4b22-8c7d-4ef5aaaaaaaa"


def test_every_pack_together_offers_the_full_catalog():
    assert [tuple(row.values()) for row in store.platform_catalog()] == [
        ("atlassian", "Atlassian Cloud", "account_id",
         "Your Atlassian account (Jira Cloud and Bitbucket Cloud) by its account id."),
        ("jira_server", "Jira Server / Data Center", "username", "Your Jira Server username."),
        ("bitbucket_server", "Bitbucket Server / Data Center", "username", "Your Bitbucket Server username."),
        ("github", "GitHub", "username", "Your GitHub login."),
        ("gitlab", "GitLab", "username", "Your GitLab username."),
    ]
    assert {spec.key: [lookup.tool for lookup in spec.lookups] for spec in PLATFORMS.values()} == {
        "atlassian": ["search_jira_users", "search_bitbucket_users"], "jira_server": ["search_jira_users"],
        "bitbucket_server": ["search_bitbucket_users"], "github": [], "gitlab": [],
    }


@pytest.mark.parametrize("value", [f"712020:{UUID}", "5b10ac8d82e05b22cc7d4ef5", f"{{{UUID}}}"])
def test_an_account_id_of_either_product_is_accepted(value):
    assert normalized_identifier(PLATFORMS["atlassian"], f" {value} ") == value


def test_a_wrong_identifier_names_the_accepted_forms():
    with pytest.raises(LinkedAccountError) as refused:
        normalized_identifier(PLATFORMS["atlassian"], "alice@example.com")
    assert (refused.value.code, refused.value.message) == (
        "invalid_account_id", "An Atlassian account id is '<number>:<uuid>', 24 hex characters or '{<uuid>}' "
                              "(Jira: Profile → the id in the address).")
    with pytest.raises(LinkedAccountError, match="A GitHub username has no spaces or slashes."):
        normalized_identifier(PLATFORMS["github"], "a/b")


@pytest.mark.parametrize(("provider", "cloud", "platform"), [
    ("bitbucket", True, "atlassian"), ("bitbucket", False, "bitbucket_server"), ("github", True, "github"),
    ("github", False, "github"), ("gitlab", False, "gitlab"), ("unknown", False, ""), ("", True, ""),
])
def test_the_scm_names_its_account_platform(provider, cloud, platform):
    assert resolution.scm_platform(provider, cloud=cloud) == platform


def test_lookup_answers_match_the_way_each_platform_names_people():
    [cloud, _] = PLATFORMS["atlassian"].lookups
    [server] = PLATFORMS["jira_server"].lookups
    assert cloud.matches("AbC", {"account_id": "AbC"}) and not cloud.matches("abc", {"account_id": "AbC"})
    assert server.matches("Alice", {"name": "alice"}) and not server.matches("Alice", {"name": "alice2"})


def test_packs_that_disagree_on_a_shared_platform_are_refused():
    first = Platform("shared", "Shared", USERNAME, "One.")
    with pytest.raises(ValueError, match="disagree"):
        composed([first, Platform("shared", "Other", USERNAME, "One.")])
    lookup = EmailLookup("tool", "a", "", "", "", "")
    owner = Platform("shared", "Shared", USERNAME, "One.", email=lookup)
    with pytest.raises(ValueError, match="same part"):
        composed([owner, owner])


@pytest.mark.asyncio
async def test_a_stored_account_of_an_absent_pack_is_kept_hidden_and_unusable(db, monkeypatch):
    user = await db.get(User, await make_user(db, admin=False))
    db.add(UserLinkedAccount(user_id=user.id, platform="github", username="alice", verification_json={}))
    await db.flush()
    assert await resolution.account_identifiers(db, user.id) == {"alice"}

    monkeypatch.delitem(PLATFORMS, "github")
    assert await store.account_rows(db, user.id) == []
    assert await resolution.account_identifiers(db, user.id) == set()
    assert await resolution.users_by_account_name(db, {"alice"}) == {}
    assert await resolution.linked_identifier(db, user.id, "github") == ""
    for change in (
        store.save_account(db, user_id=user.id, platform_key="github", identifier="bob", display_name=None,
                           actor_id=user.id),
        store.remove_account(db, user_id=user.id, platform_key="github", actor_id=user.id),
    ):
        with pytest.raises(LinkedAccountError) as refused:
            await change
        assert (refused.value.code, refused.value.status) == ("unknown_platform", 404)
        assert "github" not in refused.value.message
    row = await store.account_row(db, user.id, "github")
    assert row.username == "alice" and store.identifier_of(row) == ""


@pytest.mark.asyncio
async def test_a_link_of_an_absent_pack_never_widens_my_work(db, monkeypatch):
    user = await db.get(User, await make_user(db, admin=False))
    project = Project(name="absent-pack", description="", is_active=True, config={})
    db.add(project)
    await db.flush()
    db.add(UserLinkedAccount(user_id=user.id, platform="github", username="alice", verification_json={}))
    for source in ("github", "platform"):
        db.add(WorkItem(source_type=source, source_instance="default", source_key=f"{source}-1", title="t",
                        project_id=project.id, assignee="alice"))
    await db.flush()
    monkeypatch.delitem(PLATFORMS, "github")
    monkeypatch.setattr(assignment, "SHIPPED_SOURCE_TYPES", ())

    mine = await assignment.assignment_filter(db, user.id, func.lower(WorkItem.assignee) == "alice",
                                              preference_workspace=project.id)
    found = await db.scalars(select(WorkItem.source_type).where(WorkItem.project_id == project.id, mine))
    assert list(found) == ["platform"]


def test_without_any_offer_the_refusal_names_no_product(monkeypatch):
    monkeypatch.setattr(contract, "PLATFORMS", {})
    with pytest.raises(LinkedAccountError) as refused:
        contract.platform("github")
    assert (refused.value.status, refused.value.message) == (404, "No installed connector offers linked accounts.")
