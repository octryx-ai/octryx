"""``/knowledge/changes`` links recorded originals from authorized metadata; only opening one reads the object store."""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import event, update
from sqlalchemy.engine import Engine

from app.main import app
from app.models.project.knowledge_evidence import KnowledgeSourceRevision
from app.services.auth import get_current_user
from app.services.knowledge.access.source_acl import restrict_source
from app.services.knowledge.ledger.citations import ResolvedCitation
from app.services.knowledge.temporal import scoped_changes as scoped_changes_module
from app.services.knowledge.temporal.changes_facts import ChangeFact, ChangesResult
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace
from tests.knowledge_runtime_support import set_evidence_runtime
from tests.support.multipart_admission_support import overridden_user_credential

BASE = "/api/v1/workspaces"
ORIGIN = "https://docs.example.com/guide.pdf"


@pytest.fixture
def s3():
    runtime, client, _ = build_runtime()
    set_evidence_runtime(runtime)
    try:
        yield client
    finally:
        set_evidence_runtime(None)


@pytest.fixture
def as_user():
    def _install(user):
        app.dependency_overrides[get_current_user] = lambda: user

    yield _install
    app.dependency_overrides.pop(get_current_user, None)


@pytest_asyncio.fixture
async def workspace_id(db, as_user, s3):
    workspace_id = await seed_workspace(db)
    as_user(await fetch_user(db, await seed_member(db, workspace_id=workspace_id, role="admin")))
    return workspace_id


@pytest.fixture
def revision_statements():
    # Every SQL statement that names the source revisions table.
    statements: list[str] = []

    def record(_connection, _cursor, statement, *_rest):
        if KnowledgeSourceRevision.__tablename__ in statement:
            statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(Engine, "before_cursor_execute", record)


async def _upload(client, workspace_id: str, source_key: str = "guide") -> dict:
    response = await client.post(
        f"{BASE}/{workspace_id}/knowledge/sources",
        files={"file": ("ignored.txt", f"Content of {source_key}.\n".encode(), "text/plain")},
        headers=overridden_user_credential(),
        data={"source_key": source_key, "display_title": source_key},
    )
    assert response.status_code == 201
    return response.json()


def _fact(created: dict, *, source_url: str | None = None) -> ChangeFact:
    citation = ResolvedCitation(
        evidence_key="key", citation="Guide", revision_id=created["revision_id"], span_ordinal=1,
        object_bucket="", object_key="", content_sha256="", source_title="Guide", source_url=source_url,
        source_id=created["source_id"],
    )
    return ChangeFact("REMOVED", "An option was removed.", "Option", "Product", "2.0", citation, 1)


def _path(workspace_id: str, created: dict) -> str:
    return (
        f"{BASE}/{workspace_id}/knowledge/sources/{created['source_id']}"
        f"/revisions/{created['revision_id']}/original"
    )


@pytest.fixture
def list_facts(client, s3, monkeypatch):
    # List facts through the route; no listing may call the object store.

    async def _list(workspace_id: str, *facts: ChangeFact, facts_workspace_id: str | None = None) -> list[dict]:
        async def scoped(_db, **_options):
            result = ChangesResult("ok", "product", None, "2.0", ("2.0",), facts, len(facts))
            return facts_workspace_id or workspace_id, result

        monkeypatch.setattr(scoped_changes_module, "scoped_changes", scoped)
        s3.calls.clear()
        response = await client.post(
            f"{BASE}/{workspace_id}/knowledge/changes", json={"product": "product", "to_version": "2.0"}
        )
        assert response.status_code == 200
        assert s3.calls == []
        return response.json()["facts"]

    return _list


async def test_a_citation_without_an_origin_links_an_original_that_opens(client, s3, workspace_id, list_facts):
    created = await _upload(client, workspace_id)

    [fact] = await list_facts(workspace_id, _fact(created))

    assert (fact["source_url"], fact["original_url"]) == (None, _path(workspace_id, created))
    assert (await client.get(fact["original_url"])).status_code == 200
    assert s3.calls == ["GetObject"]


async def test_a_listed_fact_has_every_field_of_the_contract(client, workspace_id, list_facts):
    created = await _upload(client, workspace_id)

    [fact] = await list_facts(workspace_id, _fact(created, source_url=ORIGIN))

    assert fact == {
        "fact": "An option was removed.", "relation": "REMOVED", "subject": "Option", "object": "Product",
        "version": "2.0", "citation": "Guide", "cite_as": f"[Guide]({ORIGIN})", "source_title": "Guide",
        "source_url": ORIGIN, "original_url": _path(workspace_id, created), "section": None,
        "evidence_key": "key", "supporting_episodes": 1,
    }


async def test_all_wanted_revisions_are_looked_up_in_one_select(
    client, workspace_id, list_facts, revision_statements
):
    created = [await _upload(client, workspace_id, key) for key in ("first", "second", "third")]
    revision_statements.clear()

    facts = await list_facts(workspace_id, *(_fact(item) for item in [*created, created[0]]))

    assert [fact["original_url"] for fact in facts] == [
        _path(workspace_id, item) for item in [*created, created[0]]
    ]
    [statement] = revision_statements
    assert statement.lstrip().upper().startswith("SELECT")


@pytest.mark.parametrize("website", [ORIGIN, ORIGIN + "?signature=temporary"])
async def test_original_is_also_available_if_web_link_is_rejected(client, workspace_id, list_facts, revision_statements, website):
    created = await _upload(client, workspace_id)
    revision_statements.clear()

    [fact] = await list_facts(workspace_id, _fact(created, source_url=website))

    assert (fact["source_url"], fact["original_url"]) == (website, _path(workspace_id, created))
    assert len(revision_statements) == 1


async def test_a_bound_library_fact_has_no_original_link(client, db, workspace_id, list_facts):
    created = await _upload(client, workspace_id)
    library_id = await seed_workspace(db)

    [fact] = await list_facts(workspace_id, _fact(created), facts_workspace_id=library_id)

    assert fact["original_url"] is None


@pytest.mark.parametrize("damage", ["missing", "corrupted", "unavailable"])
async def test_the_route_not_the_listing_refuses_unusable_content(client, s3, workspace_id, list_facts, damage):
    created = await _upload(client, workspace_id)
    [location] = list(s3.objects)
    if damage == "missing":
        del s3.objects[location]
    elif damage == "corrupted":
        s3.objects[location] = b"tampered"
    else:
        s3.unavailable = True

    [fact] = await list_facts(workspace_id, _fact(created))

    assert fact["original_url"] == _path(workspace_id, created)
    assert (await client.get(fact["original_url"])).status_code >= 400


@pytest.mark.parametrize("column", ["object_bucket", "object_key"])
@pytest.mark.parametrize("blank", ["", "  "])
async def test_a_revision_without_object_coordinates_is_not_linked(
    client, db, workspace_id, list_facts, column, blank
):
    unrecorded = await _upload(client, workspace_id, "unrecorded")
    recorded = await _upload(client, workspace_id, "recorded")
    await db.execute(
        update(KnowledgeSourceRevision)
        .where(KnowledgeSourceRevision.id == unrecorded["revision_id"])
        .values({column: blank})
    )
    await db.commit()

    facts = await list_facts(workspace_id, _fact(unrecorded), _fact(recorded))

    assert [fact["original_url"] for fact in facts] == [None, _path(workspace_id, recorded)]


async def test_a_tombstoned_revision_is_not_linked(client, workspace_id, list_facts):
    removed = await _upload(client, workspace_id, "removed")
    kept = await _upload(client, workspace_id, "kept")
    response = await client.delete(f"{BASE}/{workspace_id}/knowledge/sources/{removed['source_id']}")
    assert response.status_code == 200

    facts = await list_facts(workspace_id, _fact(removed), _fact(kept))

    assert [fact["original_url"] for fact in facts] == [None, _path(workspace_id, kept)]


async def test_a_revision_cited_under_another_source_is_not_linked(client, workspace_id, list_facts):
    first = await _upload(client, workspace_id, "first")
    second = await _upload(client, workspace_id, "second")

    [fact] = await list_facts(workspace_id, _fact({**first, "source_id": second["source_id"]}))

    assert fact["original_url"] is None


async def test_a_source_hidden_from_the_reader_is_not_linked(client, db, as_user, workspace_id, list_facts):
    hidden = await _upload(client, workspace_id, "hidden")
    visible = await _upload(client, workspace_id, "visible")
    await restrict_source(
        db, project_id=workspace_id, source_key=hidden["source_key"], restriction="restricted",
        member_emails=("someone.else@example.com",),
    )
    await db.commit()
    as_user(await fetch_user(db, await seed_member(db, workspace_id=workspace_id, role="member")))

    facts = await list_facts(workspace_id, _fact(hidden), _fact(visible))

    assert [fact["original_url"] for fact in facts] == [None, _path(workspace_id, visible)]
