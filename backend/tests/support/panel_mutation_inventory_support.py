"""The approved principal guards and the guard placement rule shared by the panel mutation gate tests."""

from __future__ import annotations

import ast
import textwrap
from dataclasses import dataclass

#: Guards a panel mutation route may open with. Each one is proven below to reach
#: :data:`ACTIVE_PRINCIPAL_OWNER`.
APPROVED_PRINCIPAL_GUARDS = frozenset(
    {
        "require_active_api_principal",
        "require_admin_api",
        "require_admin_permission_api",
    }
)


#: Ways of getting a principal that skip the active check or the API status
#: code. A mutation route using one of these is authenticating by hand.
FORBIDDEN_PRINCIPAL_SOURCES = frozenset(
    {
        "_require_user",
        "_get_user_from_cookie",
        "principal_id_from_request",
        "load_active_principal",
        "require_active_page_principal",
    }
)


@dataclass(frozen=True)
class Placement:
    guard: str | None
    problem: str

    @property
    def ok(self) -> bool:
        return not self.problem


def _call_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Name):
            names.add(func.id)
        elif isinstance(func, ast.Attribute):
            names.add(func.attr)
    return names


def _awaited_guard(statement: ast.stmt) -> str | None:
    value = statement.value if isinstance(statement, ast.Expr | ast.Assign | ast.AnnAssign) else None
    if not isinstance(value, ast.Await) or not isinstance(value.value, ast.Call):
        return None
    func = value.value.func
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
    return name if name in APPROVED_PRINCIPAL_GUARDS else None


def guard_placement(source: str, dependency_guard: str | None = None) -> Placement:
    definition = ast.parse(textwrap.dedent(source)).body[0]
    if not isinstance(definition, ast.AsyncFunctionDef | ast.FunctionDef):
        return Placement(None, "not a function definition")

    body = list(definition.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    if not body:
        return Placement(None, "empty handler body")

    forbidden = _call_names(definition) & FORBIDDEN_PRINCIPAL_SOURCES
    if forbidden:
        return Placement(None, f"resolves a principal by hand via {sorted(forbidden)}")

    if dependency_guard in APPROVED_PRINCIPAL_GUARDS:
        return Placement(dependency_guard, "")

    guard = _awaited_guard(body[0])
    if guard:
        return Placement(guard, "")
    if _call_names(definition) & APPROVED_PRINCIPAL_GUARDS:
        return Placement(
            None,
            "an approved guard is called, but not as the first executable statement "
            f"of the handler; the handler opens with: {ast.unparse(body[0])[:80]!r}",
        )
    return Placement(None, "no approved principal guard")
