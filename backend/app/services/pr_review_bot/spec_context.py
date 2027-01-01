"""The specification for the reviewer."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...connector_registry import provider_modules, providers
from ...models import WorkflowRun
from ..workflow_runs import safe_git

MAX_SECTIONS, MAX_SPEC_CHARS = 3, 8_000
_HEADING = re.compile(r"^(#{1,3})\s+(.+)$", re.MULTILINE)
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")


def terms(changed: list[str], diff: str = "") -> set[str]:
    found = {part.lower() for path in changed for part in Path(path).with_suffix("").parts if len(part) > 3}
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            match = re.match(r"\+\s*(?:def|class|function|fun|func|const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)", line)
            if match:
                found.add(match.group(1).lower())
    return found


def sections(text: str) -> list[tuple[str, str]]:
    marks = list(_HEADING.finditer(text))
    if not marks:
        return [("", text)]
    out = [("", text[:marks[0].start()])] if text[:marks[0].start()].strip() else []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        out.append((mark.group(2).strip(), text[mark.start():end]))
    return out


def relevant(parts: list[tuple[str, str]], names: set[str], limit_sections: int, limit_chars: int) -> str:
    scored = []
    for index, (heading, body) in enumerate(parts):
        if "decision" in heading.lower():
            continue
        words = {word.lower() for word in _WORD.findall(body)}
        score = len(words & names)
        if score:
            scored.append((-score, index, body.strip()))
    chosen = sorted(sorted(scored)[:limit_sections], key=lambda item: item[1])
    text, used = [], 0
    for _score, _index, body in chosen:
        room = limit_chars - used - (2 if text else 0)  # the blank line between two parts counts too
        body = body[:max(0, room)]
        if body:
            text.append(body)
            used += len(body) + (2 if len(text) > 1 else 0)
    return "\n\n".join(text)


def repository_spec(root: str, changed: list[str], names: set[str]) -> tuple[str, str]:
    from ..workflow_runs.review.spec_decisions import spec_for_change

    if not root:
        return "", ""
    base = Path(root)
    spec = spec_for_change(base, tuple(changed))
    if spec is None:
        return "", ""
    text = relevant(sections(spec.read_text(encoding="utf-8", errors="replace")), names, MAX_SECTIONS,
                    MAX_SPEC_CHARS)
    return (spec.relative_to(base).as_posix(), text) if text else ("", "")


async def linked_pages(db: AsyncSession, run: WorkflowRun, names: set[str]) -> tuple[list[dict[str, Any]], list[str]]:
    pages, notes = [], []
    for kind, reader in provider_modules("review_spec", point="review.specification").items():
        matches, warnings = await reader.read_pages(db, run, names)
        for match in matches:
            if isinstance(match["page"], str):
                pages.append(match)
                continue
            page = {**match["page"], "provider_label": providers()[kind].label}
            pages.append({**match, "page": page})
        notes.extend(warnings)
    return pages, notes


async def spec_context(db: AsyncSession, run: WorkflowRun, root: str, base: str, head: str) -> dict[str, Any]:
    changed = (await safe_git.git(root, "diff", "--name-only", base, head))[1].splitlines() if root and base else []
    diff = (await safe_git.git(root, *safe_git.DIFF, base, head))[1] if root and base else ""
    names = terms([path for path in changed if path.strip()], diff)
    path, text = repository_spec(root, changed, names)
    pages, notes = await linked_pages(db, run, names)
    added = ([{"title": f"specification {path}: the sections this change touches", "text": text}] if text else [])
    added += [{"title": page["title"], "text": page["text"]} for page in pages]
    if added:
        context = dict(run.context or {})
        context["review_context_sections"] = [*(context.get("review_context_sections") or []), *added]
        run.context = context
    references = [item["page"] if isinstance(item["page"], dict) else
                  {"id": item["page"], "title": item["title"], "provider_label": "Page"} for item in pages]
    return {key: value for key, value in (("path", path), ("pages", references),
                                          ("notes", notes)) if value}


__all__ = ["linked_pages", "relevant", "repository_spec", "sections", "spec_context",
           "terms"]
