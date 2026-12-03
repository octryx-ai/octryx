from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import APIKey, AuditLog, DataExportJob, User
from app.tools.admin_impl._admin_user_accounts import AdminDeleteUserTool
from app.tools.context import ToolContext
from tests.policy_engine_support import make_user


@pytest.mark.asyncio
async def test_deleting_a_user_with_history_deactivates_and_keeps_the_history(db):
    admin_id, user_id = await make_user(db, admin=True), await make_user(db, admin=False)
    history = [
        AuditLog(user_id=user_id, action="POST /api/test", details={}),
        DataExportJob(created_by=user_id, export_type="user_data_gdpr", scope_type="user", scope_id=user_id,
                      format="json", status="completed", summary_json={}),
        APIKey(user_id=user_id, name="ci", key_hash=uuid.uuid4().hex, key_prefix="ocx_test"),
    ]
    db.add_all(history)
    await db.commit()
    kept = [(type(row), row.id) for row in history]
    context = ToolContext(user_id=admin_id, project_ids=[], roles=["admin"], session_id="", project_config={}, db=db)

    result = await AdminDeleteUserTool().execute({"user_id": user_id, "action": "delete"}, context)

    assert result["status"] == "deactivated", result
    db.expire_all()
    assert (await db.get(User, user_id)).is_active is False
    for model, row_id in kept:
        assert (await db.execute(select(model.id).where(model.id == row_id))).scalar_one_or_none() == row_id
