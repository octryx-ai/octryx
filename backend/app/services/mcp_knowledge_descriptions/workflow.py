"""Descriptions of the workflow confirmation and phase output tools."""

from __future__ import annotations

from .notes import WORKSPACE_NOTE

# Without the Workspace note: ``register_phase_output_tools`` takes the note from its caller.
PHASE_OUTPUT_TEXTS = {
    "submit_definition_of_ready": (
        "Workflow run triage phase only: record the run's Work item's Definition of Ready. type is feature, "
        "bug, task or incident (it selects the follow-up workflow); a feature names its acceptance criteria, a "
        "bug its reproduction steps and the expected and actual behaviour; name the affected repository as "
        "provider:owner/repo; list every open question. The server decides whether the item is ready."
    ),
    "submit_test_contract": (
        "Workflow run phase that proposes the test contract only (e.g. Clarify): submit it as data, never as "
        "chat text. criteria is a list of {id, text, tests, command} — tests are {id, role} with the test's node "
        "id (file path, class, name: tests/test_totals.py::test_rounds_half_up) and role new (new behaviour: "
        "fails before the change — on an assertion, or at its import while the code is new — passes after it) or "
        "regression (an existing test that must "
        "keep passing); a test the branch already passes cannot be new; command runs them — or {id, text, "
        "manual_only: true, manual_reason} for a criterion no test can prove. Simpler and equivalent: "
        "criteria_lines, one string per criterion 'id | text | command | test ids' (test ids comma separated, "
        "'(regression)' after a regression test; command 'manual: <reason>' for a manual criterion); send "
        "criteria or criteria_lines. The server records it and "
        "drafts the Work item's change plan from it for the user to confirm; nothing else needs write "
        "rights. A refusal lists what to fix."
    ),
    "submit_reproduction": (
        "Workflow run reproduce phase only: after running the tests, submit the test ids that reproduce the "
        "bug (node ids: path/to/test_file.py::test_name) and the symptom they show. The user confirms them "
        "against the tests the platform saw failing."
    ),
    "submit_incident_hypothesis": (
        "Workflow run hypothesis phase only: submit the incident's most likely cause, impact, next step, "
        "whether a code fix is needed, and the sources (URLs or citations of the evidence read) it rests on. "
        "It becomes the bug ticket's text if the user opens one."
    ),
    "submit_feature_documentation": (
        "Workflow run documentation phase only: submit the feature documentation as data — title, what the "
        "feature does, why it exists, how to use it (notes optional). Prose only: the server adds the confirmed "
        "acceptance criteria with their tests and the ticket and pull request links; the user confirms the page "
        "and the platform publishes it."
    ),
    "submit_work_plan": (
        "Workflow run phase that plans the work only (the coordinator): split the story into items agents "
        "build at the same time. contract: the shared interface every item follows (API shapes, component "
        "names, test ids). items: a list of {id, title, role, model?, depends_on, paths, appends_to?, "
        "instructions, "
        "proofs, reopen?} — id lower case letters, digits and '-'; role one of the workflow's roles; depends_on "
        "the ids it needs merged first; paths the relative globs only this item changes (items that can run at "
        "the same time may not share any); appends_to shared files an item it depends on owns, where it only "
        "adds its entries; proofs the test ids under its own paths that show it works; reopen true sends a "
        "merged item back "
        "to work. Every problem is listed at once; while the items run a revised plan may not change a running "
        "item."
    ),
    "submit_story_plan": (
        "Workflow run phase that splits an epic into stories only: submit the stories in build order. stories is "
        "a list of {title, goal, criteria, spec_sections, depends_on_titles}: a unique title, the story's goal, "
        "at least one acceptance criterion, the spec sections it builds, and the titles of earlier stories it "
        "depends on. The platform creates the stories under the epic; a refusal lists what to fix."
    ),
    "submit_phase_result": (
        "Workflow run phase that declares its possible results only: record the result the phase ends with — "
        "value is exactly one of the results its contract lists — and a one-line summary of why. The phase is "
        "done only once a result is recorded; a following condition routes on it."
    ),
    "submit_change_plan": (
        "Workflow run plan phase only: submit the change plan before the build. parts: what the change consists "
        "of; paths: the relative files or globs it will change (folder/** for a folder); endpoints: the API "
        "endpoints it changes; expensive: the expensive path classes the paths touch (migrations, auth, "
        "public_api, infra by default); risks; open_questions. A plan with expensive classes waits for a "
        "person's approval; the build may only write inside its paths."
    ),
}

WORKFLOW_DESCRIPTIONS = {
    "workflow_confirm": (
        "Confirm a pending workflow approval (approval_id from workflow_select). The user is asked in "
        "the permission prompt; only their acceptance approves it. Returns the selected contract."
        + WORKSPACE_NOTE
    ),
    **{name: text + WORKSPACE_NOTE for name, text in PHASE_OUTPUT_TEXTS.items()},
}

__all__ = ["PHASE_OUTPUT_TEXTS", "WORKFLOW_DESCRIPTIONS"]
