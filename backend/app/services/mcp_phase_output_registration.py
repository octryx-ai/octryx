"""The phase output tools on the Knowledge MCP server (``workflow_runs/phase_outputs``). A refusal raises ``ToolError``,
so the recorded tool call is an error."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .lenient_arguments import criteria_from_lines, structured
from .mcp_knowledge_descriptions import PHASE_OUTPUT_TEXTS
from .mcp_tool_call import Call


def _recorded(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("state") != "recorded":
        raise ToolError(f"{result.get('reason') or result.get('state')}: {result.get('message') or ''}".strip())
    return result


def register_phase_output_tools(server: FastMCP, call: Call, *, workspace_note: str) -> None:
    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_definition_of_ready"] + workspace_note)
    async def submit_definition_of_ready(
        type: str, summary: str, acceptance_criteria: list[str] | str | None = None,
        reproduction_steps: list[str] | str | None = None, expected: str | None = None, actual: str | None = None,
        repository: str | None = None, open_questions: list[str] | str | None = None, ctx: Context | None = None,
    ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_definition_of_ready", {
            "type": type, "summary": summary,
            "acceptance_criteria": structured(acceptance_criteria, name="acceptance_criteria"),
            "reproduction_steps": structured(reproduction_steps, name="reproduction_steps"), "expected": expected,
            "actual": actual, "repository": repository,
            "open_questions": structured(open_questions, name="open_questions")}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_test_contract"] + workspace_note)
    async def submit_test_contract(
        criteria: list[dict[str, Any]] | str | None = None, summary: str | None = None,
        open_questions: list[str] | str | None = None, criteria_lines: list[str] | str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        # Gemma via Bedrock mangles lists of objects: criteria_lines is the flat form; a list sent
        # as text in Gemma's notation is read back (lenient_arguments).
        given = criteria_from_lines(criteria_lines) if criteria_lines else structured(criteria, name="criteria")
        return _recorded(await call(ctx, "submit_test_contract", {
            "criteria": given or [], "summary": summary,
            "open_questions": structured(open_questions, name="open_questions")}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_reproduction"] + workspace_note)
    async def submit_reproduction(
        tests: list[str] | str, symptom: str, steps: list[str] | str | None = None,
        explanation: str | None = None, ctx: Context | None = None,
    ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_reproduction", {
            "tests": structured(tests, name="tests"), "symptom": symptom, "steps": structured(steps, name="steps"),
            "explanation": explanation}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_incident_hypothesis"] + workspace_note)
    async def submit_incident_hypothesis(
        summary: str, cause: str, impact: str, next_step: str, code_fix_needed: bool, sources: list[str],
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_incident_hypothesis", {
            "summary": summary, "cause": cause, "impact": impact, "next_step": next_step,
            "code_fix_needed": code_fix_needed, "sources": sources}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_feature_documentation"] + workspace_note)
    async def submit_feature_documentation(
        title: str, what: str, why: str, how_to_use: str, notes: str | None = None, ctx: Context | None = None,
    ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_feature_documentation", {
            "title": title, "what": what, "why": why, "how_to_use": how_to_use, "notes": notes}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_work_plan"] + workspace_note)
    async def submit_work_plan(contract: str, items: list[dict[str, Any]] | str, ctx: Context | None = None
                               ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_work_plan", {"contract": contract,
                                                              "items": structured(items, name="items") or []}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_story_plan"] + workspace_note)
    async def submit_story_plan(stories: list[dict[str, Any]] | str, ctx: Context | None = None) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_story_plan", {"stories": structured(stories, name="stories") or []}))

    from ..tool_definitions.workflow_outputs import SPEC_STUDIO_DESCRIPTION

    @server.tool(description=SPEC_STUDIO_DESCRIPTION + workspace_note)
    async def submit_spec_studio(
        title: str, screens: list[dict[str, Any]] | str, spec_mode: str | None = None, target: str | None = None,
        summary: str | None = None, spec_path: str | None = None, language: str | None = None,
        out_of_scope: list[str] | str | None = None, stories: list[dict[str, Any]] | str | None = None,
        design: dict[str, Any] | str | None = None, nav: list[dict[str, Any]] | str | None = None,
        questions: list[dict[str, Any]] | str | None = None, rules: list[dict[str, Any]] | str | None = None,
        acceptance: list[dict[str, Any]] | str | None = None, requirements: list[dict[str, Any]] | str | None = None,
        glossary: list[dict[str, Any]] | str | None = None, conditions: list[dict[str, Any]] | str | None = None,
        flow: dict[str, Any] | str | None = None, ctx: Context | None = None,
    ) -> dict[str, Any]:
        loose = {"screens": screens, "out_of_scope": out_of_scope, "stories": stories, "design": design, "nav": nav,
                 "questions": questions, "rules": rules, "acceptance": acceptance, "requirements": requirements,
                 "glossary": glossary, "conditions": conditions, "flow": flow}
        return _recorded(await call(ctx, "submit_spec_studio", {
            "title": title, "spec_mode": spec_mode, "target": target, "summary": summary, "spec_path": spec_path,
            "language": language, **{key: structured(value, name=key, kind=dict if key in ("design", "flow") else list)
               for key, value in loose.items()}}))

    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_phase_result"] + workspace_note)
    async def submit_phase_result(value: str, summary: str | None = None, ctx: Context | None = None
                                  ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_phase_result", {"value": value, "summary": summary}))


def register_change_plan_tool(server: FastMCP, call: Call, *, workspace_note: str) -> None:
    @server.tool(description=PHASE_OUTPUT_TEXTS["submit_change_plan"] + workspace_note)
    async def submit_change_plan(
        parts: list[str] | str, paths: list[str] | str, endpoints: list[str] | str | None = None,
        expensive: list[str] | str | None = None, risks: list[str] | str | None = None,
        open_questions: list[str] | str | None = None, ctx: Context | None = None,
    ) -> dict[str, Any]:
        return _recorded(await call(ctx, "submit_change_plan", {
            name: structured(value, name=name) for name, value in (
                ("parts", parts), ("paths", paths), ("endpoints", endpoints), ("expensive", expensive),
                ("risks", risks), ("open_questions", open_questions))}))


__all__ = ["register_change_plan_tool", "register_phase_output_tools"]
