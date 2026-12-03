from __future__ import annotations

from sqlalchemy import select

from app.models import AuditLog, User
from app.services.check_proposals.approver import may_approve

BASE = "/api/v1/workspaces/{ws}/check-proposals/settings"


async def test_the_approver_setting_decides_who_approves_and_only_a_workspace_admin_changes_it(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    ids = {role: await seed_member(db, workspace_id=workspace_id, role=role) for role in ("owner", "admin", "member")}
    await db.commit()

    async def approvers() -> set[str]:
        return {role for role, user_id in ids.items() if await may_approve(db, await db.get(User, user_id),
                                                                           workspace_id)}

    assert await approvers() == {"owner"}  # the default, workspace_owner, admits the owner only

    url = BASE.format(ws=workspace_id)
    refused = await client.put(url, json={"approver_permission": "workspace_admin"}, headers=bearer(ids["member"]))
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "workspace_admin_required"
    invalid = await client.put(url, json={"approver_permission": "anyone"}, headers=bearer(ids["owner"]))
    assert invalid.status_code == 422 and invalid.json()["detail"]["code"] == "setting_invalid"
    assert (await client.put(url, json={"approver": "x"}, headers=bearer(ids["admin"]))).status_code == 422
    empty = await client.put(url, json={}, headers=bearer(ids["admin"]))
    assert empty.status_code == 422 and empty.json()["detail"]["code"] == "no_change"

    # Who approves is changed only by whom the current setting admits; the threshold by any Workspace admin.
    widened = await client.put(url, json={"approver_permission": "workspace_admin"}, headers=bearer(ids["admin"]))
    assert widened.status_code == 403 and widened.json()["detail"]["code"] == "approver_permission_missing"
    assert (await client.put(url, json={"threshold": 3}, headers=bearer(ids["admin"]))).status_code == 200
    same = await client.put(url, json={"sources": None, "threshold": 3}, headers=bearer(ids["admin"]))
    assert same.status_code == 200  # an unchanged value is neither stored again nor audited
    changed = await client.put(url, json={"approver_permission": "workspace_admin"}, headers=bearer(ids["owner"]))
    assert changed.status_code == 200, changed.text
    assert changed.json()["approver_permission"] == {"value": "workspace_admin", "source": "workspace"}
    assert (await client.get(url, headers=bearer(ids["member"]))).json()["threshold"]["value"] == 3
    db.expire_all()
    assert await approvers() == {"owner", "admin"}
    audits = (await db.execute(select(AuditLog).where(AuditLog.action == "check_proposal.settings_changed")
                               .order_by(AuditLog.created_at))).scalars().all()
    assert [(row.user_id, row.details["changed"]) for row in audits] == [
        (ids["admin"], {"threshold": {"from": 2, "to": 3}}),
        (ids["owner"], {"approver_permission": {"from": "workspace_owner", "to": "workspace_admin"}})]


async def test_a_platform_admin_approves_where_they_own_the_workspace_and_nowhere_else(db):
    from app.models.security.user import UserProject
    from tests.knowledge_evidence_seed_support import seed_workspace

    owned, other = await seed_workspace(db), await seed_workspace(db)
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    db.add(UserProject(user_id=admin.id, project_id=owned, role="owner"))
    await db.commit()

    assert await may_approve(db, admin, owned) is True
    assert await may_approve(db, admin, other) is False


async def test_an_approver_refusal_never_names_a_fixed_role(client, db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
    from tests.policy_engine_support import bearer

    workspace_id = await seed_workspace(db)
    admin = await seed_member(db, workspace_id=workspace_id, role="admin")
    await db.commit()

    refused = await client.post(f"/api/v1/workspaces/{workspace_id}/check-proposals/from-session/OCX-001",
                                headers=bearer(admin))

    detail = refused.json()["detail"]
    assert refused.status_code == 403 and detail["code"] == "approver_permission_missing"
    assert "check approvers" in detail["message"] and "Lessons and checks › Approvers" in detail["message"]
