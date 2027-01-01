---
title: Workflows
---

The workflows agents run: their steps, their checks and what the checks found.

### What you do here
- Draw and test a workflow.
- Publish a tested draft.
- Review check results after each turn.

### Next steps
- [Define reusable actions](/chat?area=workflows&tab=tasks)
- [Schedule automated work](/chat?area=workflows&tab=schedulers)
- [Open the workflows](/chat?area=workflows&tab=workflowList)
- [Review check results](/chat?area=workflows&tab=workflowChecks)
- [Review the agents that run them](/chat?area=agents&tab=agents)

### Good to know
- New to the workflow designer? Read the [Workflow designer guide](guide:workflow-designer/index): reading, building from scratch, conditions, approvals, checks, publishing.
- Published revisions cannot be changed; publishing governed changes may need a second approver.
- In a workflow's Canvas, **+ Step** and **+ Check** open a side panel; the workflow changes only with **Add step** or **Add check**. A click on a step or check opens its settings; **Move earlier**, **Move later** and **Remove** (⋯) are there.
- A **strict** step: the turn cannot finish until the tool ran (two reminders, then not verified; octryx-claude's Stop blocks). A **guided** step: one reminder, then the turn continues.
- The independent review of a run's change also gets **code map facts** from the device's launcher: removed route guards, removed handler calls, moved routes and callers outside the change. They are data for the reviewer, never a blocker on their own. A device turns them off with `review_map_facts: off` in the launcher's `config.json`.
