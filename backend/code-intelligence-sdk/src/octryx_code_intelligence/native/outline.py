import ast
from pathlib import Path
from typing import Any

__all__ = ["python_outline"]


def python_outline(file_path: Path, text: str) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(text, filename=str(file_path))
    except SyntaxError:
        return []

    nodes: list[dict[str, Any]] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.parents: list[str] = []

        def _push(self, *, node: ast.AST, kind: str, name: str) -> None:
            start = int(getattr(node, "lineno", 1) or 1)
            end = int(getattr(node, "end_lineno", start) or start)
            signature = name
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                signature = f"{name}({', '.join(arg.arg for arg in node.args.args)})"
            nodes.append(
                {
                    "name": name,
                    "kind": kind,
                    "line": start,
                    "end_line": end,
                    "language": "python",
                    "signature": signature,
                    "parents": list(self.parents),
                    "backend": "python_ast",
                }
            )

        def visit_ClassDef(self, node: ast.ClassDef) -> Any:
            self._push(node=node, kind="class", name=node.name)
            self.parents.append(node.name)
            self.generic_visit(node)
            self.parents.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
            self._push(node=node, kind="function", name=node.name)
            self.parents.append(node.name)
            self.generic_visit(node)
            self.parents.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
            self._push(node=node, kind="async_function", name=node.name)
            self.parents.append(node.name)
            self.generic_visit(node)
            self.parents.pop()

    Visitor().visit(tree)
    return nodes
