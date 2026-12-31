# Octryx Workflow SDK

Internal Python package for graph validation and bounded workflow execution. Python 3.12 or later.
The SDK has no runtime dependencies. It is built from this checkout and is not published separately.

From the repository root, install it in a clean environment with
`python -m pip install ./backend/workflow-sdk`. Backend developers can use
`cd backend && uv sync --locked --extra dev` to install the editable package with Octryx.

```python
from octryx_workflow import Edge, Node, ancestors, select_exit, topological_order

nodes = [Node("check", "gate"), Node("finish", "outcome")]
edges = [Edge("pass", "check", "finish", when="passed")]
assert topological_order([node.id for node in nodes], edges) == ["check", "finish"]
assert ancestors("finish", edges) == {"check"}
assert select_exit(edges, "check", "passed") == edges[0]
```

Forward traversal ignores explicit loops. Ordering returns `None` for a forward cycle.
Routing uses the first exact match in definition order. Before execution, call
`validate_edges` for missing endpoints, duplicate edge IDs, invalid edge kinds and
unbounded or misdirected loops. The host validates node types, allowed outcomes,
route uniqueness and permissions.

## Public modules

The package root is the only public module.

- `octryx_workflow`: graph validation, bounded execution, events, recovery and agent turns

## Compatibility boundary

Import from `octryx_workflow`. The names listed in `__all__` define the public surface.
Implementation modules and backend adapters are internal. Keep engine names opaque,
serialize the string values of locations and use a stable event namespace. The package
is pre-release. Pin the exact version and test the wheel with its matching host before
upgrading. No database driver, agent CLI or model-provider SDK is required by this core.

## Run a step

A step starts with the result of an already activated node. A host supplies three
callbacks. It resolves a route, takes an edge and activates the target. A plain
`None` result selects an unconditional route. Return `WAIT` to yield control to
the host, including after completing a run. A paused edge can return `None`
from `take` to prevent the target from being activated.

```python
import asyncio
from octryx_workflow import WAIT, Edge, Halt, Node, drive, select_exit, validate_edges

nodes = {key: Node(key, kind) for key, kind in [("start", "start"), ("review", "approval"), ("end", "outcome")]}
edges = [Edge("ask", "start", "review"), Edge("accept", "review", "end", when="approved")]
assert not validate_edges(nodes, edges)

async def take(edge):
    return nodes[edge.target]

async def activate(node):
    return WAIT

async def step(node, result):
    return await drive(node, result, max_transitions=1,
                       resolve=lambda n, v: select_exit(edges, n.id, v),
                       take=take, activate=activate)

async def main():
    waiting = await step(nodes["start"], None)
    assert waiting.reason is Halt.SUSPENDED and waiting.node.id == "review"
    finished = await step(waiting.node, "approved")
    assert finished.node.id == "end"

asyncio.run(main())
```

The transition budget applies to one call. Reaching a wait on its last move is valid.
A further move returns `Halt.LIMIT`. Resume with the returned `node` and `value` to avoid
repeating the last activation. A suspended step has the value `WAIT`, never `None`: supply
the real result to continue. `WAIT` is process-local, so do not persist it. The host decides how to handle `Halt.NO_EXIT`.
For loops, use `next_round(used, limit)` inside `take` with the effective limit.
Persist the returned counter with the transition, or pause when the result is `None`.
Use `resumable_loop` to verify a saved edge ID against its pinned definition.
The host owns durable state, transactions, authorization and external actions.
Callback exceptions propagate without automatic retries.

Run `python -I -m unittest discover -s backend/workflow-sdk/tests` after installation.
The repository regression script builds a wheel and runs the tests in a fresh environment.

## Event delivery and recovery

Use one stable UUID namespace per logical event family. Generate each ID with
`EventStream.event_id` from a durable key. Allocate `next_cursor` under the
stream lock and commit the event with the state change. Publish after commit.
An exhausted cursor raises an error instead of wrapping.

`EventStream.replay` accepts ordered deliveries after an exclusive cursor.
Filtered streams may have gaps. The method ignores repeated IDs at the same
position and rejects conflicting positions, including a repeat of an
acknowledged event in the same batch. Persist the returned cursor only
after the client acknowledges the batch. A disconnect can replay earlier
deliveries, so consumers must deduplicate by event ID.

Before releasing a transaction for external work, persist the claim token
and capture a `Checkpoint` with the run, step, version and pinned facts.
Pin the definition revision as a fact. An empty run, key or token is refused, and
facts compare by type and value at every depth.
When the result arrives, refresh the run and call `changes` with the token
stored under the checkpoint key. Reject stale results. An empty change list
still requires an atomic version check in the host transaction before applying
the result. Never log the checkpoint or send it to a client.

`lease_active` compares UTC instants and treats naive timestamps as UTC.
After a crash the host must reconcile a potentially applied operation using
its durable intent and provider evidence. Expiry alone cannot establish that
a write is safe to repeat. The SDK stores no credentials or durable records.

## Agent runtimes

An `AgentStep` names one pass of a node on a thread. Start every agent turn with
`await execute(step, executor, prompt=..., idempotency_key=...)`. A `StepExecutor` is
a `Runtime` with a `bind` method that makes it the only executor of that step. The host
must void a competing claim no later than the commit of the turn, or return a
`TurnRefused` before anything is sent. A fallback to another model or profile is a
further attempt of the same step.

`execute` uses `dispatch`, the lower-level submission. Bind a `Runtime` to an authorized thread and target in the host. Pass a
`TurnRequest` to `await dispatch(runtime, request)` with a stable idempotency
key for the logical attempt. An empty `resume_session_id` starts fresh.
The host checks access, selects the engine and profile, and routes the turn.
Local devices support Claude Code and Codex. The managed server runner ships
with Codex only. A governed Claude model can answer a Codex request without
running Claude Code on the server. An explicit request for an unavailable
engine returns `device_engine_missing`.

A `TurnHandle` identifies the accepted turn and records the actual engine
and location. Acceptance does not imply completion. Persist the handle with
the workflow transition. Pass it to `await control.stop(handle)` on a
`TurnControl` bound to the authorized actor. A job can be reused, so check
the session, job and turn together before stopping it. A true result means
the stop was requested. Reconcile completion from runner events.

A `TurnSubmitted` reports acceptance without an addressable turn, for example when the
turn waited for a free runner. It cannot be stopped through a `TurnControl`. The
host's own dispatch record decides whether it may be sent again.

A `TurnRefused` carries the reason for the host's wait or fallback policy.
A transport exception leaves the outcome unknown. Reconcile before retrying.
Dispatch calls the adapter once. Durable deduplication belongs to the host.
