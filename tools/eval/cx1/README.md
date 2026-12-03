# Context pack and map measurement

Measures whether the launcher's context pack gets a coding agent to the right file faster, on tasks it was not tuned
on, and holds the seeded review cases for the review map's delta.

## Tasks
- `tasks/f4_f9.json`: the acceptance tasks F4–F9: six real 0.0.2 fixes (four Python, two TypeScript), each starting
  at the parent of its fix commit. `real` are the fix's source files, `primary` the file the pack must name.
- `tasks/reference.json`: F1–F3 (they tuned the pack's confidence gate) and T1–T3 (the pack's in-sample tasks). They are
  reported, never used for acceptance.
- `seeded/cases.json`: ten seeded defects (three auth guards removed, three callers broken by a signature change, two
  changed functions no test reaches, two routes moved), each a real commit plus edits, and five clean commits.

`frozen.json` holds the sha256 of these files, recorded on 2026-11-28 before any map tuning. `measure.py run` refuses
to run when one changed. A task is never edited to fit a result: a wrong task is dropped and named in the report.

## Rerunning
The tasks and seeded cases pin commits of the project's development history (each fix's parent commit). They run in a
clone that has those commits; the published repository is a single snapshot commit without that history, so there
the harness stops with the missing commit's name. `seeded.py verify` needs the same commits. What you need besides:
`git`, Python 3.12 and, for the model arm, the `claude` CLI signed in to your own account (`--agent stub` needs none).

```
# the pack of a given launcher, plain against pack, 5 runs per arm with claude -p (sonnet)
python tools/eval/cx1/measure.py run --launcher <checkout>/clients/octryx-claude --out results/candidate.json
# the same pipeline without a model: the stub reads what the prompt names and edits the first file
python tools/eval/cx1/measure.py run --launcher clients/octryx-claude --agent stub --runs 1 --out /tmp/stub.json
# metrics and the acceptance against a baseline result (the current pack)
python tools/eval/cx1/measure.py report results/candidate.json --baseline results/baseline.json
python tools/eval/cx1/seeded.py verify
python tools/eval/cx1/seeded.py apply <case-id> <worktree>
```
The harness checks the tasks out in a throwaway worktree (`--worktree`, or `$CX1_WORKTREE`; default
`octryx-cx1-eval` in the system's temporary folder), never in the working copy. Pack recall comes from the pack itself (the `paths` of its event when the launcher has them, else the
paths its text names), so it is the same for every agent; the call and token numbers of a stub run measure nothing.

## Acceptance
- recall: the pack names the primary file on at least as many of F4–F9 as the baseline pack;
- calls before the first edit: the pack arm's medians over F4–F9 at least 20 % below the plain arm's;
- no task more than 2 calls worse with the pack than plain.
