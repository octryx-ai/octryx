"""The contract a phase turn follows: the phase's inline definition plus the run facts."""

from __future__ import annotations

from typing import Any

from octryx_code_intelligence import read_diff

from ...models import WorkflowRun
from ..workflow_checks.library import FAILED as CHECK_FAILED
from .graph import PhasedNode
from .phase_marker import RUN_PHASE_CONTRACT_KEY

WARNINGS_RULE = ("code_style_warnings never block and are not this phase's task: fix one only in lines you change "
                 "anyway. The phase is done when its checks pass (the tests after your last change first).")
ITEM_ITERATION_KEY = "item_iteration"
# A teamwork item's synthetic phase carries its own task (``item_definition.item_node``): its proofs, never the
# other items' of the same role.
ITEM_TASKS_KEY = "item_tasks"


def phase_definition(run: WorkflowRun, node: PhasedNode) -> dict[str, Any]:
    config = dict(node.config)
    item_iteration = config.pop(ITEM_ITERATION_KEY, None)
    item_tasks = config.pop(ITEM_TASKS_KEY, None)
    contract = dict(config.get("workflow_contract") or {})
    context = run.context or {}
    phase: dict[str, Any] = {
        "title": node.title,
        "iteration": int(item_iteration or (run.node_state or {}).get("iteration") or 1),
    }
    contract[RUN_PHASE_CONTRACT_KEY] = phase
    config["workflow_contract"] = contract
    _phase_io(run, node, config, contract, phase)
    _feedback(context, node.id, phase, first_item_pass=item_iteration == 1)
    if contract.get("capability_class") in ("change", "deliver"):
        _build_facts(run, config, phase, item_tasks)
    if bug := context.get("bug_report"):
        phase["bug_report"] = bug
    _restrict_paths(config)
    return config


def _phase_io(run: WorkflowRun, node: PhasedNode, config: dict, contract: dict, phase: dict) -> None:
    from .phase_outputs import OUTPUT_SPECS, available_inputs, phase_inputs, phase_output

    inputs = available_inputs(run, phase_inputs(node))
    if inputs:
        phase["inputs"] = inputs
    if spec := OUTPUT_SPECS.get(phase_output(node)):
        phase["output"] = {"kind": spec.kind, "tool": spec.tool}
    from .conditions import declared_result_values
    from .phase_outputs import RESULT_TOOL

    results = list(declared_result_values(node.config))
    if results:
        phase["result"] = {"tool": RESULT_TOOL, "values": results}
        contract["checks"] = [*(contract.get("checks") or []), {
            "type": "tool_called", "params": {"tools": [RESULT_TOOL]}, "blocking": True,
            "description": f"Result recorded with {RESULT_TOOL} (one of: {', '.join(results)})"}]
        policy = dict(config.get("tool_policy") or {})
        policy["allowlist"] = list(dict.fromkeys([*(policy.get("allowlist") or []), RESULT_TOOL]))
        config["tool_policy"] = policy


def _feedback(context: dict, node_id: str, phase: dict, *, first_item_pass: bool) -> None:
    carried = (context.get("carried") or {}).get(node_id) or {}
    failed = [item for item in (carried.get("result") or {}).get("results") or []
              if isinstance(item, dict) and item.get("outcome") == CHECK_FAILED]
    findings = [str(item.get("description") or item.get("type") or "") for item in failed]
    phase["findings"] = [item for item in findings if item]
    reviewed = any(item.get("type") in {"review_passed", "artefact_review_passed"} for item in failed)
    if reviewed:
        from .review.verdict import verdict_from_record

        record = context.get("review")
        if isinstance(record, dict) and record.get("mode") == "artefact":
            from ..workflow_run_contracts.artefact_verdict import recorded_verdict

            verdict = recorded_verdict(record)
        else:
            verdict = verdict_from_record(record)
        phase["review_findings"] = [
            finding.render() for finding in (verdict.findings if verdict is not None else ())]
    # A first-pass item is new work, not a revision of the story's previous change.
    if first_item_pass:
        return
    answers = [str(item.get("text") or "") for item in context.get("po_answers") or []
               if isinstance(item, dict) and not item.get("replaced_by")]
    if not answers:
        return
    phase["product_owner_answers"] = answers
    if not reviewed:
        from .review.verdict import verdict_from_record

        verdict = verdict_from_record(context.get("review"))
        if verdict is not None:
            phase["review_findings"] = [item.render() for item in verdict.findings]
            phase["review_assumptions"] = list(verdict.assumptions)
    # The pass's own change, else the one the engine kept when this pass started (a new pass clears device_change).
    patch = str(dict(context.get("device_change") or {}).get("patch") or "") or str(
        dict(context.get("previous_device_change") or {}).get("patch") or "")
    if patch.strip():
        phase["previous_change"] = previous_change(patch)


def _build_facts(run: WorkflowRun, config: dict, phase: dict, item_tasks: list | None) -> None:
    from .task_list import BUILD_RULE, for_roles, phase_roles, run_task_list, sets_task_list

    # Explicit item tasks, including an empty list, take precedence over the story's role assignments.
    if item_tasks is not None:
        tasks = [dict(task) for task in item_tasks if isinstance(task, dict)]
    elif sets_task_list(config):
        tasks = []
    else:
        tasks = for_roles(run_task_list(run), phase_roles(config))
    if tasks:
        phase["task_list"] = tasks
        phase["task_list_rule"] = BUILD_RULE
    if warnings := (run.context or {}).get("code_style_warnings"):
        phase["code_style_warnings"] = str(warnings)
        phase["code_style_warnings_rule"] = WARNINGS_RULE
    from .pipeline_failure import failure_for_agent

    if red := failure_for_agent(run):
        phase["pipeline_failure"] = red
    from .hands_on.step import failure_for_agent as hands_on_failure

    if red := hands_on_failure(run):
        phase["hands_on_failure"] = red
    from .evidence_pause import rerun_hint

    if hint := rerun_hint(run, str(getattr(run, "current_node_id", None) or "")):
        phase["test_evidence_hint"] = hint
    from .size_class.steps import agent_facts

    if size := agent_facts(run):
        phase["size_class"] = size


def _restrict_paths(config: dict) -> None:
    from .path_rules import PATH_UNCHECKED_TOOLS, has_path_rules

    if has_path_rules(config):
        # Shell writes bypass the path decision: never offered while path rules apply (also refused at publish).
        policy = dict(config.get("tool_policy") or {})
        policy["denylist"] = sorted({*(policy.get("denylist") or []), *PATH_UNCHECKED_TOOLS})
        policy["allowlist"] = [item for item in policy.get("allowlist") or [] if item not in PATH_UNCHECKED_TOOLS]
        config["tool_policy"] = policy


# A follow-up pass gets its own change instead of re-orienting from scratch.
MAX_PREVIOUS_PATCH = 12_000
PREVIOUS_CHANGE_NOTE = (
    "The working folder still holds this change from your earlier pass (the patch is against the run's base). Do not "
    "read whole files or list the repository again to orient yourself: work from this patch, and open only the parts "
    "the product owner answers and the review findings name, with Grep or with Read and an offset and limit."
)


def previous_change(patch: str) -> dict:
    files = list(dict.fromkeys(file.path for file in read_diff(patch).files if file.path))
    small = len(patch) <= MAX_PREVIOUS_PATCH
    return {"files": files, "note": PREVIOUS_CHANGE_NOTE, **({"patch": patch} if small else
                                                            {"patch_omitted": f"{len(patch)} characters"})}


__all__ = ["ITEM_ITERATION_KEY", "ITEM_TASKS_KEY", "MAX_PREVIOUS_PATCH", "phase_definition", "previous_change"]
