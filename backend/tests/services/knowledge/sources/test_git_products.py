"""Repository product filters follow connector metadata even if the file bytes stay the same."""

import pytest
from sqlalchemy import delete, select

from app.models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PROJECT_REVISION,
    OUTBOX_STATE_APPLIED,
    OUTBOX_STATE_CLAIMED,
    OUTBOX_STATE_PENDING,
    KnowledgeProjectionOutboxEntry,
    KnowledgeRevisionScope,
)
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.retrieval.evidence import retrieve_workspace_evidence
from app.services.knowledge.sources.sync.git_products import refresh_repository_products
from app.services.knowledge.sources.sync.items import ConnectorRef
from tests.services.knowledge.test_knowledge_git_repository_source import (  # noqa: F401
    REPO,
    SHA,
    FakeGitHub,
    _drain,
    _revisions,
    _run,
    _setup,
    dns,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("dns")]


async def _scopes(db):
    return (await db.scalars(select(KnowledgeRevisionScope).execution_options(populate_existing=True))).all()


async def _entries(db):
    return (await db.scalars(select(KnowledgeProjectionOutboxEntry).where(
        KnowledgeProjectionOutboxEntry.operation == OUTBOX_OPERATION_PROJECT_REVISION
    ).execution_options(populate_existing=True))).all()


def _remote():
    remote = FakeGitHub()
    remote.trees[SHA] = {"src/main.py": b"def main():\n    return True\n"}
    return remote


async def test_unchanged_repository_reconciles_missing_and_changed_scope_without_new_revisions(db):
    setup = await _setup(db, keys=("first",))
    authorized, _, runtime, [row] = setup
    row.products, row.version = ["shared"], "1"
    await db.commit()
    remote = _remote()
    await _run(db, setup, remote)
    [initial] = await _scopes(db)
    assert (initial.products, initial.version) == (["shared", REPO], "1")
    await _drain(db, runtime)
    await db.execute(delete(KnowledgeRevisionScope))
    await db.commit()
    again = await _run(db, setup, remote)
    assert again.report["unchanged"] == 1
    [restored] = await _scopes(db)
    assert restored.products == ["shared", REPO]
    [entry] = await _entries(db)
    assert entry.state == OUTBOX_STATE_PENDING
    await _drain(db, runtime)
    row.products, row.version = [REPO, "new"], "2"
    await db.commit()
    await _run(db, setup, remote)
    [changed] = await _scopes(db)
    assert (changed.products, changed.version) == ([REPO, "new"], "2")
    await _drain(db, runtime)
    await _run(db, setup, remote)
    [entry] = await _entries(db)
    assert entry.state == OUTBOX_STATE_APPLIED
    assert await _revisions(db, authorized.project_id) == 1
    for product in (REPO, "new", "shared"):
        result = await retrieve_workspace_evidence(
            db, runtime=runtime, authorized=authorized, query_text="main", products=[product],
        )
        assert bool(result.evidence) == (product != "shared")


async def test_repository_scope_respects_project_and_live_projection_lease(db):
    setup = await _setup(db, keys=("first",))
    authorized, _, _, [row] = setup
    await _run(db, setup, _remote())
    [entry] = await _entries(db)
    row.products = ["new"]
    entry.state = OUTBOX_STATE_CLAIMED
    await db.commit()
    result = await refresh_repository_products(db, project_id=authorized.project_id, connector_id=row.id)
    assert result == {"updated": 0, "busy": 1}
    [scope] = await _scopes(db)
    assert scope.products == [REPO]
    entry.state = OUTBOX_STATE_PENDING
    await db.flush()
    with pytest.raises(InvalidEvidenceRequestError):
        await refresh_repository_products(db, project_id="other", connector_id=row.id)
    assert await refresh_repository_products(db, project_id=authorized.project_id, connector_id=row.id) == {
        "updated": 1, "busy": 0,
    }
    await db.flush()
    [updated] = await _scopes(db)
    assert updated.products == ["new", REPO]


async def test_repository_slug_is_stable_across_labels_and_respects_explicit_product_limit(db):
    _, _, _, [row] = await _setup(db, keys=("first",))
    row.scope = {"remote": "https://example.org/team/Example_API.git", "display_name": "Friendly Label"}
    assert ConnectorRef.of(row).products == ("example-api",)
    row.products = [f"key-{n}" for n in range(8)]
    assert ConnectorRef.of(row).products == tuple(row.products)


async def test_backfill_batches_make_progress_and_stop_without_rewriting_healthy_revisions(db):
    setup = await _setup(db, keys=("first",))
    authorized, _, _, [row] = setup
    remote = _remote()
    remote.trees[SHA]["src/other.py"] = b"value = 1\n"
    await _run(db, setup, remote)
    row.products = ["shared"]
    await db.commit()
    for count in (1, 1, 0):
        result = await refresh_repository_products(db, project_id=authorized.project_id, connector_id=row.id,
                                                   batch_size=1)
        assert result == {"updated": count, "busy": 0}
        await db.commit()
    assert [scope.products for scope in await _scopes(db)] == [["shared", REPO]] * 2


async def test_returning_to_an_earlier_blob_updates_only_the_wanted_revision(db):
    setup = await _setup(db, keys=("first",))
    authorized, _, runtime, [row] = setup
    remote = _remote()
    other = "d" * 40
    remote.trees[other] = {"src/main.py": b"def main():\n    return False\n"}
    for sha, product in ((SHA, "first"), (other, "second"), (SHA, "third")):
        row.products = [product]
        await db.commit()
        remote.refs["main"] = sha
        await _run(db, setup, remote)
        await _drain(db, runtime)
    assert await _revisions(db, authorized.project_id) == 2
    assert sorted(scope.products for scope in await _scopes(db)) == [["second", REPO], ["third", REPO]]
