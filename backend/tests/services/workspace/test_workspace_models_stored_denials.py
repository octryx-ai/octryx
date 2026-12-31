"""Saving the Models page over an untidy stored policy works and keeps every denial that was in force."""

from __future__ import annotations

import pytest

from tests.policy_engine_support import bearer, make_user
from tests.services.workspace.test_workspace_models import ROUTE, _setup

pytestmark = pytest.mark.asyncio

GENERAL = "octryx-general"


@pytest.mark.parametrize(("mode", "selected"), [("all_cleared", []), ("selected", [GENERAL])])
@pytest.mark.parametrize(("denied", "kept"), [
    (["", " elsewhere ", None, 7, "elsewhere"], ["elsewhere", "7"]),
    (["", "  "], []),
    (["", GENERAL, "elsewhere"], ["elsewhere"]),  # the page allows this model again; the other denial stays
    ("elsewhere", []),  # never in force: the admission check reads only a list
], ids=["untidy", "only-blank", "allowed-again", "no-list"])
async def test_a_save_keeps_the_denials_in_force(client, db, mode, selected, denied, kept):
    admin = await make_user(db, admin=True)
    project, _target = await _setup(db, "internal", model_policy={"allowed_aliases": [GENERAL, ""],
                                                                "denied_aliases": denied})
    saved = await client.put(ROUTE.format(project.id), headers=bearer(admin), json={
        "mode": mode, "selected": selected, "default": None, "task_overrides": {}})
    assert saved.status_code == 200, saved.text
    await db.refresh(project)
    assert project.config["model_policy"] == {
        "allowed_aliases": selected, "allow_all_admitted_aliases": mode == "all_cleared", "denied_aliases": kept}
