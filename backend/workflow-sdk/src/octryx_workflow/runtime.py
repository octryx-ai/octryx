"""Agent turn contracts. The host owns engine selection, access checks and transport."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class Location(StrEnum):
    DEVICE = "device"
    SERVER = "server"


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnRequest:
    run_id: str
    node_id: str
    entry: int
    session_id: str
    idempotency_key: str
    prompt: str = field(repr=False)
    resume_session_id: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if not all((self.run_id, self.node_id, self.session_id, self.idempotency_key)):
            raise ValueError("a turn needs a run, node, session and idempotency key")
        if type(self.entry) is not int or self.entry < 0:
            raise ValueError("invalid node entry")


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnRef:
    session_id: str
    job_id: str
    turn_id: str

    def __post_init__(self) -> None:
        if not all((self.session_id, self.job_id, self.turn_id)):
            raise ValueError("incomplete turn reference")


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnHandle(TurnRef):
    engine: str
    location: Location

    def __post_init__(self) -> None:
        TurnRef.__post_init__(self)
        if not self.engine or not isinstance(self.location, Location):
            raise ValueError("incomplete runtime handle")


@dataclass(frozen=True, slots=True)
class TurnRefused:
    reason: str


@dataclass(frozen=True, slots=True)
class TurnSubmitted:
    """Accepted without an addressable turn. The host's own dispatch record decides recovery."""

    session_id: str

    def __post_init__(self) -> None:
        if not self.session_id:
            raise ValueError("a submitted turn needs a session")


class TurnControl(Protocol):
    async def stop(self, turn: TurnRef) -> bool:
        """Request cancellation only if this exact turn is still active."""
        ...


class Runtime(Protocol):
    async def start(self, request: TurnRequest) -> TurnHandle | TurnSubmitted | TurnRefused: ...


async def dispatch(runtime: Runtime, request: TurnRequest) -> TurnHandle | TurnSubmitted | TurnRefused:
    """Submit once. A refusal is explicit. A transport exception has an unknown outcome."""
    result = await runtime.start(request)
    if isinstance(result, TurnRefused):
        return result
    if not isinstance(result, (TurnHandle, TurnSubmitted)) or result.session_id != request.session_id:
        raise ValueError("runtime returned an unrelated turn")
    return result
