"""Role assignments must survive a successful edit and remain unchanged after a rejected one."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Role, User, UserRole
from app.tools.admin_impl._admin_user_accounts import AdminCreateUserTool, AdminUpdateUserTool
from app.tools.context import ToolContext
from tests.policy_engine_support import make_user

pytestmark = pytest.mark.asyncio


async def _roles(db, user_id):
    rows = await db.execute(select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(
        UserRole.user_id == user_id))
    return {row[0] for row in rows.all()}


async def test_create_and_update_roles(db):
    admin_id = await make_user(db, admin=True)
    names = [f"r-{uuid.uuid4().hex[:8]}" for _ in range(2)]
    db.add_all([Role(name=name) for name in names])
    await db.commit()
    context = ToolContext(user_id=admin_id, project_ids=[], roles=["admin"], session_id="", project_config={}, db=db)
    username = f"u{uuid.uuid4().hex[:8]}"
    created = await AdminCreateUserTool().execute(
        {"username": username, "email": f"{username}@x.invalid", "password": "Long-Pass-1!", "roles": names[:1]}, context)
    assert created["status"] == "created" and created["user"]["roles"] == names[:1]
    user_id = created["user"]["id"]
    assert await _roles(db, user_id) == {names[0]}

    updated = await AdminUpdateUserTool().execute(
        {"username": username, "display_name": " New ", "is_active": False, "roles": names[1:]}, context)
    assert updated == {"status": "updated", "username": username,
                       "changes": ["display_name → New", "is_active → False", f"roles → {names[1:]}"]}
    assert await _roles(db, user_id) == {names[1]}

    short = await AdminUpdateUserTool().execute({"username": username, "password": "x"}, context)
    assert short == {"error": "New password must be at least 8 characters"}
    nothing = await AdminUpdateUserTool().execute({"username": username}, context)
    assert nothing == {"message": "No changes provided", "user_id": user_id}

    for bad in ("nope", None):
        refused = await AdminUpdateUserTool().execute({"username": username, "roles": [names[0], bad]}, context)
        assert refused == {"error": f"Role '{bad}' does not exist"}
        await db.rollback()
        assert await _roles(db, user_id) == {names[1]}

    other = f"u{uuid.uuid4().hex[:8]}"
    refused = await AdminCreateUserTool().execute(
        {"username": other, "email": f"{other}@x.invalid", "password": "Long-Pass-1!", "roles": ["nope"]}, context)
    assert refused == {"error": "Role 'nope' does not exist. Available: admin, operator, viewer"}
    await db.rollback()
    assert (await db.execute(select(User).where(User.username == other))).scalar_one_or_none() is None
