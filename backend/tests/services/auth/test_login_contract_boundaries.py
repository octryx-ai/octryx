"""The shared login checks sit below the workflows: auth, OAuth and devices use them without loading each other."""

from __future__ import annotations

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

SERVICES = Path(__file__).resolve().parents[3] / "app" / "services"


def _imports(tree: ast.AST, package: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):  # imports inside functions count too
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package) if node.level else str(node.module)
            found.update({base} | {f"{base}.{alias.name}" for alias in node.names})
    return found


def _service_packages(package: str) -> set[str]:
    own = f"app.services.{package}"
    used: set[str] = set()
    for path in (SERVICES / package).glob("*.py"):
        for name in _imports(ast.parse(path.read_text(encoding="utf-8")), own):
            parts = name.split(".")
            if parts[:2] == ["app", "services"] and len(parts) > 2 and parts[2] != package:
                used.add(parts[2])
    return used


@pytest.mark.parametrize(("package", "allowed"), [
    ("login_state", set()),
    ("phone_access", {"login_state"}),
    ("oauth_provider", {"login_state", "security_scope_contract"}),
])
def test_the_lower_packages_depend_on_nothing_above_them(package, allowed):
    assert list((SERVICES / package).glob("*.py"))
    assert _service_packages(package) <= allowed


def test_auth_checks_a_phone_without_the_mobile_workflows():
    used = _service_packages("auth")
    assert "phone_access" in used
    assert not used & {"mobile", "devices", "oauth_provider"}


def test_mobile_needs_no_device_or_oauth_workflow():
    assert not _service_packages("mobile") & {"devices", "oauth_provider"}


def _defined_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def test_login_state_phone_access_and_audiences_are_the_only_definitions():
    from app.services.login_state import device_grant, device_validity, web_login
    from app.services.oauth_provider import audiences
    from app.services.phone_access import contract, phones, session, surfaces

    owners = (device_grant, device_validity, web_login, audiences, contract, phones, session, surfaces)
    owned = {name for owner in owners for name in owner.__all__} - {"CONFIG_KEY"}  # a common name
    consumers = [path for package in ("agent_gateway", "auth", "devices", "mobile", "oauth_provider")
                 for path in (SERVICES / package).glob("*.py") if path != Path(audiences.__file__)]
    consumers.append(SERVICES / "mcp_knowledge_protocol.py")
    second = {f"{path.relative_to(SERVICES)}::{name}" for path in consumers
              for name in _defined_names(ast.parse(path.read_text(encoding="utf-8"))) & owned}
    # The device channel has its own refusal of that name: "device_revoked", not the phone's "mobile_device_revoked".
    assert second == {"devices/channel_protocol.py::REASON_REVOKED"}


def test_a_relative_import_inside_a_function_is_seen():
    tree = ast.parse("def f():\n    from ..mobile.session import x\n")
    assert "app.services.mobile.session" in _imports(tree, "app.services.auth")


def test_mobile_passes_the_phone_checks_on():
    from app.services.mobile import contract, devices, session
    from app.services.phone_access import contract as phone_contract
    from app.services.phone_access import phones, surfaces
    from app.services.phone_access import session as phone_session

    assert devices.phone_refusal is phones.phone_refusal
    assert devices.revoke_user_phones is phones.revoke_user_phones
    assert session.phone_may_use is surfaces.phone_may_use
    assert session.PHONE_SURFACES is surfaces.PHONE_SURFACES
    assert session.mobile_access_refusal is phone_session.mobile_access_refusal
    assert session.mobile_session_id is phone_session.mobile_session_id
    for name in phone_contract.__all__:
        assert getattr(contract, name) == getattr(phone_contract, name)
        assert name in contract.__all__
