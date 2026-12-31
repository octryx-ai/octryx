"""The platform-admin check and the admin panel schemas are used through their public names only."""

from __future__ import annotations

import ast
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Role, User, UserRole
from app.schemas.admin import admin_panel
from app.services import access_control
from tests.guards._import_graph import app_sources, index_sources
from tests.guards._private_imports import private_references

BACKEND = Path(__file__).resolve().parents[2]
PRIVATE_POLICY = "app.services.access_control._user_is_admin"
PRIVATE_SCHEMAS = "app.schemas.admin.admin_panel._"


def _is_private_target(target: str) -> bool:
    return target == PRIVATE_POLICY or target.startswith(PRIVATE_SCHEMAS)


def test_the_app_uses_only_the_public_names():
    index = index_sources(app_sources())
    found = {item for module in index.app_modules for item in private_references(index, module)
             if _is_private_target(item.partition(" -> ")[2])}
    assert found == set()


def test_the_tests_use_only_the_public_names():
    found = set()
    for path in (BACKEND / "tests").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module:
                found.update(f"{path.name}: {node.module}.{alias.name}" for alias in node.names
                             if _is_private_target(f"{node.module}.{alias.name}"))
    assert found == set()


def test_the_schema_package_exports_every_listed_model_under_its_own_name():
    assert admin_panel.__all__ == sorted(set(admin_panel.__all__))
    assert all(getattr(admin_panel, name).__name__ == name for name in admin_panel.__all__)


def test_the_private_policy_name_is_gone():
    assert not hasattr(access_control, "_user_is_admin")


@pytest.mark.parametrize(("role_name", "expected"), [
    ("admin", True), (" Admin ", True), ("administrator", False), (None, False),
])
async def test_the_public_policy_keeps_its_role_name_rule(db, role_name, expected):
    suffix = uuid.uuid4().hex
    user = User(id=f"u-{suffix}", username=f"u-{suffix}", email=f"{suffix}@example.com", password_hash="x")
    db.add(user)
    if role_name is not None:
        role = await db.scalar(select(Role).where(Role.name == role_name))
        if role is None:
            role = Role(id=f"r-{suffix}", name=role_name)
            db.add(role)
        await db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.flush()
    assert await access_control.user_is_admin(db, user.id) is expected
