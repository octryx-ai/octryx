"""Acceptance-criteria coverage gate for change plans."""

from __future__ import annotations

import shlex
from collections import Counter
from collections.abc import Iterable
from typing import Any

from ...command_analysis.command_match import git_normalized
from ...command_analysis.command_parser import raw_command_segments
from ...command_analysis.command_tokens import MAX_NESTING, SHELLS, WRAPPERS, Segment, is_env_assignment

# validation_plan entries with these sources are placeholders, not proofs.
PLACEHOLDER_COMMAND_SOURCES = {"manual_required"}

# Plan types whose approval is always coverage-gated, even without criteria.
COVERAGE_GATED_PLAN_TYPES = {"coding_change", "configuration_change"}

_GIT_DIFF_COMMANDS = frozenset({"diff", "diff-files", "diff-index", "diff-tree", "show"})
_SHELL_PLUMBING = frozenset(": ] cd echo exit export false for printf return set true unset".split())
_SHELL_KEYWORDS = frozenset("{ } ! if then elif else fi while until do done".split())
# Filters by the number of operands up to which they read standard input instead of a file.
_FILTER_OPERANDS = {
    "awk": 1, "cat": 0, "grep": 1, "head": 0, "less": 0, "more": 0, "sed": 1, "sort": 0, "tail": 0, "uniq": 0, "wc": 0,
}


def _program(segment: Segment) -> str:
    return segment[0].rpartition("/")[2]


def _has_substitution(word: str) -> bool:
    return "$(" in word or "`" in word


def _is_whitespace_check(segment: Segment) -> bool:
    words = git_normalized(segment)
    if len(words) < 3 or _program(words) != "git" or words[1] not in _GIT_DIFF_COMMANDS:
        return False
    options = words[2 : words.index("--")] if "--" in words else words[2:]
    return "--check" in options


def _is_plumbing(segment: Segment) -> bool:
    return _program(segment) in _SHELL_PLUMBING or segment[0].startswith("#")


def _handles_other_output(segment: Segment) -> bool:
    # A filter of standard input, or a test of an exit status or of the output of commands listed on their own.
    name, arguments = _program(segment), segment[1:]
    if name in {"[", "[[", "test"}:
        return any(word in {"$", "$?"} or _has_substitution(word) for word in arguments)
    if name in {"tee", "tr"}:
        return True
    limit = _FILTER_OPERANDS.get(name)
    if limit is None:
        return False
    options = [word for word in arguments if word.startswith("-")]
    if name == "grep" and any(
        word == "--recursive" or (not word.startswith("--") and set(word) & {"r", "R"}) for word in options
    ):
        return False
    operands = [word for word in arguments if not word.startswith("-") and (limit or not word.isdigit())]
    return len(operands) <= limit


def _inline_script(words: Segment) -> str | None:
    name = _program(words)
    if name == "eval":
        return " ".join(words[1:])
    if name not in SHELLS:
        return None
    index, inline = 1, False
    while index < len(words) and words[index].startswith(("-", "+")):
        option = words[index]
        if option.startswith("--"):
            takes_value = option in {"--init-file", "--rcfile"}
        else:
            inline = inline or (option[0] == "-" and "c" in option)
            takes_value = "o" in option or "O" in option
        index += 2 if takes_value else 1
    if not inline:
        return None
    return words[index] if index < len(words) else ""


def _unwrapped(segment: Segment) -> tuple[Segment, list[str]]:
    scripts: list[str] = []
    for index, word in enumerate(segment):
        if is_env_assignment(word):
            if _has_substitution(word):
                scripts.append(shlex.join(("echo", word.partition("=")[2])))
        elif word not in _SHELL_KEYWORDS and word not in WRAPPERS:
            return segment[index:], scripts
    return (), scripts


def _executed_segments(command: str, depth: int = 0) -> list[Segment] | None:
    text = command.strip()
    dangling = text.endswith(("&&", "|")) and not text.endswith("\\|")
    if dangling or text.startswith(("&", "|", ";")) or depth > MAX_NESTING:
        return None
    segments = raw_command_segments(text)
    if segments is None:
        return None
    executed: list[Segment] = []
    for segment in segments:
        words, scripts = _unwrapped(segment)
        script = _inline_script(words) if words else None
        if script is not None:
            scripts.append(script)
        elif words:
            executed.append(words)
        for inner in scripts:
            nested = _executed_segments(inner, depth + 1)
            if nested is None:
                return None
            executed.extend(nested)
    return executed


def _only_checks_whitespace(segments: list[Segment]) -> bool:
    return any(_is_whitespace_check(segment) for segment in segments) and all(
        _is_whitespace_check(segment) or _is_plumbing(segment) or _handles_other_output(segment)
        for segment in segments
    )


def is_whitespace_check_only(command: str) -> bool:
    return _only_checks_whitespace(_executed_segments(command) or [])


def _is_functional(command: str) -> bool:
    # A malformed command proves nothing, so it never counts as functional validation.
    segments = _executed_segments(command)
    if segments is None or all(_is_plumbing(segment) for segment in segments):
        return False
    return not _only_checks_whitespace(segments)


def functional_commands(commands: Iterable[str]) -> list[str]:
    return [command for command in commands if _is_functional(command)]


def _explicit_id(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or "").strip()


def _unused_id(index: int, taken: set[str]) -> str:
    while f"AC{index}" in taken:
        index += 1
    return f"AC{index}"


def normalize_acceptance_criteria(raw: Any) -> list[dict[str, Any]]:
    criteria: list[dict[str, Any]] = []
    entries = list(raw or [])
    # Explicit ids are reserved first: a generated id never takes one that a later criterion names.
    reserved = {_explicit_id(entry) for entry in entries if isinstance(entry, dict)}
    used: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        criterion_id = _explicit_id(entry)
        if not criterion_id or criterion_id in used:
            criterion_id = _unused_id(index, reserved | used)
        used.add(criterion_id)
        commands = [
            str(command).strip()
            for command in (entry.get("validation_commands") or [])
            if str(command or "").strip()
        ]
        criteria.append({
            "id": criterion_id,
            "text": text,
            "source": str(entry.get("source") or "work_item").strip(),
            "validation_commands": commands,
        })
    return criteria


def derive_unit_acceptance_criteria(change_units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Fallback for unit-based plans without operator criteria: a unit without any validation command blocks approval.
    return normalize_acceptance_criteria(
        [
            {
                "id": f"AC{index}",
                "text": str(unit.get("scope") or unit.get("repository_name") or "").strip(),
                "source": "change_unit",
                "validation_commands": list(unit.get("validation_commands") or []),
            }
            for index, unit in enumerate(change_units, start=1)
        ]
    )


def enforceable_commands(validation_plan: list[Any]) -> set[str]:
    commands: set[str] = set()
    for entry in validation_plan or []:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("source") or "").strip() in PLACEHOLDER_COMMAND_SOURCES:
            continue
        command = str(entry.get("command") or "").strip()
        if command:
            commands.add(command)
    return commands


def evaluate_acceptance_coverage(
    criteria: list[dict[str, Any]],
    validation_plan: list[Any],
    *,
    functional_required: bool = True,
) -> dict[str, Any]:
    enforceable = enforceable_commands(validation_plan)
    evaluated: list[dict[str, Any]] = []
    uncovered_ids: list[str] = []
    for criterion in criteria:
        matched = [command for command in criterion.get("validation_commands") or [] if command in enforceable]
        covered = bool(functional_commands(matched) if functional_required else matched)
        evaluated.append({
            **criterion,
            "covered": covered,
            "matched_commands": matched,
            "whitespace_check_only": bool(matched) and all(is_whitespace_check_only(value) for value in matched),
        })
        if not covered:
            uncovered_ids.append(str(criterion.get("id")))
    return {
        "criteria": evaluated,
        "uncovered_ids": uncovered_ids,
        "enforceable_commands": sorted(enforceable),
    }


def acceptance_coverage_blockers(
    *,
    plan_type: str,
    criteria: list[dict[str, Any]],
    validation_plan: list[Any],
    has_change_units: bool,
    human_verified_ids: list[str],
) -> list[str]:
    changes_code = plan_type in COVERAGE_GATED_PLAN_TYPES or has_change_units
    if not criteria and not changes_code:
        return []
    if not criteria:
        return [
            "Plan defines no acceptance criteria: every requirement clause of the "
            "work item must map to an enforceable validation command before approval."
        ]
    verified = {str(value).strip() for value in human_verified_ids if str(value or "").strip()}
    report = evaluate_acceptance_coverage(criteria, validation_plan, functional_required=changes_code)
    id_counts = Counter(str(criterion.get("id")) for criterion in criteria)
    blockers = [
        f"human_verified_criteria references unknown criterion id '{value}'"
        for value in sorted(verified - set(id_counts))
    ]
    # Plans stored with duplicate ids: one takeover must not clear several criteria.
    ambiguous = {value for value in verified if id_counts[value] > 1}
    blockers += [
        f"human_verified_criteria references criterion id '{value}', which several criteria share"
        for value in sorted(ambiguous)
    ]
    for criterion in report["criteria"]:
        if criterion["covered"] or str(criterion.get("id")) in verified - ambiguous:
            continue
        if criterion["whitespace_check_only"]:
            problem = (
                "is only covered by a whitespace check, which does not validate behavior; "
                "it has no functional validation command"
            )
        elif criterion["matched_commands"]:
            problem = "is only covered by commands that are malformed or validate no behavior"
        else:
            problem = "has no enforceable validation command"
        blockers.append(
            f"{criterion['id']}: \"{criterion['text']}\" {problem} "
            "(add one to the plan, or take it over explicitly via human_verified_criteria)"
        )
    return blockers


__all__ = [
    "COVERAGE_GATED_PLAN_TYPES",
    "PLACEHOLDER_COMMAND_SOURCES",
    "acceptance_coverage_blockers",
    "derive_unit_acceptance_criteria",
    "enforceable_commands",
    "evaluate_acceptance_coverage",
    "functional_commands",
    "is_whitespace_check_only",
    "normalize_acceptance_criteria",
]
