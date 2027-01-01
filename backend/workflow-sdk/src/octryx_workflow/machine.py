"""Bounded execution between two suspension points. The host owns all effects."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum, auto

from .graph import Edge, Node

# None is a valid result selecting an unconditional edge.
WAIT = object()


class Halt(Enum):
    SUSPENDED = auto()
    NO_EXIT = auto()
    LIMIT = auto()


@dataclass(frozen=True, slots=True)
class StepResult:
    reason: Halt
    node: Node
    transitions: int
    value: object = None


async def drive(
    node: Node,
    value: object,
    *,
    resolve: Callable[[Node, object], Edge | None],
    take: Callable[[Edge], Awaitable[Node | None]],
    activate: Callable[[Node], Awaitable[object]],
    max_transitions: int,
) -> StepResult:
    """Continue from an activated node. A fresh call starts a new transition budget.

    Return WAIT from activation to yield control, including after a terminal action.
    A take that pauses before activation returns None. Only the host can determine
    the persisted position in that case. Exceptions propagate to the host transaction.
    A suspended step carries WAIT, so feeding it back moves nothing without a real result.
    """
    if type(max_transitions) is not int or max_transitions < 0:
        raise ValueError("max_transitions must be a non-negative integer")
    count = 0
    while value is not WAIT:
        if count >= max_transitions:
            return StepResult(Halt.LIMIT, node, count, value)
        edge = resolve(node, value)
        if edge is None:
            return StepResult(Halt.NO_EXIT, node, count, value)
        target = await take(edge)
        if target is None:
            return StepResult(Halt.SUSPENDED, node, count, WAIT)
        node = target
        count += 1
        value = await activate(node)
    return StepResult(Halt.SUSPENDED, node, count, WAIT)


@dataclass(frozen=True, slots=True)
class LoopProgress:
    used: int
    iteration: int


def next_round(used: int, limit: int) -> LoopProgress | None:
    """Plan a bounded loop. The initial visit is iteration one and consumes no retries."""
    if type(used) is not int or type(limit) is not int or used < 0 or limit < 0:
        raise ValueError("loop counts must be non-negative integers")
    if used >= limit:
        return None
    return LoopProgress(used=used + 1, iteration=used + 2)
