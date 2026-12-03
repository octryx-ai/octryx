from __future__ import annotations

from types import SimpleNamespace

from app.models import User
from app.services.ai_marking_responsible import responsible_name


async def test_a_post_names_only_an_active_person_of_the_workspace_itself(db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

    workspace_id = await seed_workspace(db)
    gone = await seed_member(db, workspace_id=workspace_id, role="member", username="demo-gone")
    (await db.get(User, gone)).is_active = False
    await db.commit()
    run = SimpleNamespace(requested_by=gone, responsible_user_id=None, project_id=workspace_id, context={})

    # A switched-off requester is not named, and no platform admin stands in for a Workspace they may not see.
    assert await responsible_name(db, run=run, own_admins_only=True) is None

    owner = await seed_member(db, workspace_id=workspace_id, role="owner", username="demo-owner")
    (await db.get(User, owner)).display_name = "Demo Owner"
    await db.commit()
    assert await responsible_name(db, run=run, own_admins_only=True) == "Demo Owner"
