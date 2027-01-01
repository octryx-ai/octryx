"""Which roles a stored grant gives, whatever shape it was stored in."""

from __future__ import annotations

import pytest

from app.services.workspace_access.role_grants import granted_roles, merged_roles, roles_by_rule


@pytest.mark.parametrize(("stored", "primary", "roles"), [
    ([" Owner ", "owner", "Reader"], None, ["owner", "reader"]),
    ("Author", "owner", ["author"]),
    ([], "owner", ["owner"]),
    (None, "owner", ["owner"]),
    (None, None, ["member"]),
    # Named but unusable roles never fall back to the stronger primary role.
    (["", None], "owner", ["member"]),
])
def test_a_grant_gives_its_named_roles_else_its_primary_role(stored, primary, roles):
    assert granted_roles(stored, primary) == roles


def test_merging_keeps_the_first_role_first():
    assert merged_roles(["reader"], ["owner", "reader", "owner"]) == ["reader", "owner"]


def test_a_rule_counts_by_the_roles_current_name_not_the_stored_one():
    config = {"role_access_assignments": [{"role_id": "r1", "role": "admin", "project_roles": ["owner"]}]}
    assert roles_by_rule(config, {"admin"}, {"r1": "viewer"}) == []
    assert roles_by_rule(config, {"viewer"}, {"r1": "viewer"}) == ["owner"]


@pytest.mark.parametrize("config", [
    None, [], {}, {"role_access_assignments": {"role": "viewer"}}, {"role_access_assignments": ["viewer", {}]},
])
def test_a_malformed_rule_grants_nothing(config):
    assert roles_by_rule(config, {"viewer"}, {}) == []
