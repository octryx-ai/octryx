"""Teams Calling backend services; loading them binds the handlers of the call events the Teams channel reports."""

from ..teams_call_state.call_events import bind_call_event_handlers
from .event_handlers import CALL_EVENT_HANDLERS

bind_call_event_handlers(CALL_EVENT_HANDLERS)
