# Flow generation measurement

Measures how often "a flow from words" turns a description into the right line of blocks, with the
exact prompt the product sends (`backend/app/services/flows/generation_prompt.py`).

## Cases
`cases.json`: 15 descriptions (a Workspace owner's daily brief among them, one in German, one prompt injection) in one fixed
world of four connected sources. Each names what a right answer has:
- `required` sources are all read, and nothing outside `required` + `allowed` is read;
- a line that reads anything also writes the brief (Compose);
- `approval`: `required` (an approval block), `none` (no approval block) or `any`;
- `gaps`: each word appears in one of the named gaps (`""`: at least one gap is named);
- `no_blocks`: the answer has no blocks at all (only gaps);
- `schedule`: `true` (a schedule is named) or the expected `cron` (and `timezone`);
- every answered line compiles (`compile_blocks`) within the product's 3 attempts.

`frozen.json` holds the sha256 of `cases.json`, recorded before the prompt was tuned. `measure.py run` refuses to run
when it changed. A case is never edited to fit a result: a wrong case is dropped and named in the report.

## Running
```
# 15 cases x 3 runs with claude -p (sonnet): your own signed-in claude CLI answers the product's prompt, no API key
backend/.venv/bin/python tools/eval/flowgen/measure.py run --runs 3 --out /tmp/flowgen.json
backend/.venv/bin/python tools/eval/flowgen/measure.py report /tmp/flowgen.json
```

## Results (2026-11-30, `claude -p --model sonnet`, 15 cases x 3 runs)
| Prompt | Pass rate | Cases passing every run | Misses |
|---|---|---|---|
| Baseline (as frozen) | 42/45 = 93 % | 14/15 | `jira-and-builds` 0/3: the octryx source's title does not say it lists failed PR builds |
| + each source says what it lists (`Source.lists`) | 40/45 = 89 % | 12/15 | `github-zendesk-gaps` 0/3, `salesforce-only-gap` 2/3: a look-alike source read in place of the named system |
| + "a named system is read only from its own source" (shipped) | 42/45 = 93 % | 13/15 | `github-zendesk-gaps` 1/3 (Jira and the service desk read for GitHub and Zendesk), `stalled-handovers` 2/3 (no schedule once) |

Tuning stopped here: the next fix would name the systems of a case in the prompt. Every answer that compiled was a
line of listed blocks over connected sources; nothing was published (generation never publishes).

## Triggers (2026-12-01/02)
`cases_when.json`: 7 trigger cases in the same world plus the Workspace's `when_types`. The cases are:
- a new service desk request;
- CI red;
- a mail with no mail type bound;
- a mail with the mail-inbox plugin bound;
- every weekday morning and also on a failed run;
- a filtered P1 incident;
- an injection.

The cases were frozen in `frozen.json` before the prompt learned triggers. Scored on top of the line checks:
- the proposed `when` types and sources;
- required filter keys;
- "no when" where none fits, plus the gap word;
- no schedule where none is asked.

```
backend/.venv/bin/python tools/eval/flowgen/measure.py run --cases cases_when.json --runs 3 --out /tmp/when.json
```

| Prompt | Pass rate | Trigger and schedule checks | Misses |
|---|---|---|---|
| First trigger rules | 15/21 = 71 % | 17/21 | service desk request without its source 0/3; a look-alike read for the unbound mail; one P1 run with no when |
| + name the source of a named system | 15/21 = 71 % | 16/21 | the model now named the service desk request a gap |
| + a source's tickets, requests and incidents are Work items | 12/21 = 57 % | 18/21 | P1 without a when 0/3; the mail cases read octryx |
| + each change gets a when or a gap, never neither | 13/21 = 62 % | 21/21 | only reads: ci-red read Jira twice, the mail cases read octryx |
| + the starting item comes with the change; read only what is asked besides (shipped) | 15/21 = 71 % | 21/21 | only `mail-no-type` and `mail-plugin-bound` read octryx to say who should answer |

Tuning stopped here:
- Every trigger and schedule check now passes in every run.
- The remaining miss is a reading choice the case did not allow: octryx for "who should answer it". It is arguably right, but the case stays as frozen.

The original 15 cases with the shipped prompt score 42/45 = 93 %, the same as before.
- `github-zendesk-gaps` went from 1/3 to 0/3: the known look-alike read of Jira.
- `stalled-handovers` went from 2/3 to 3/3.

Nothing was armed. A proposed When is set only by the person's own tick when making the flow, through `set_when`.
