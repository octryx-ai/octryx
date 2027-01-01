"""What a gateway content refusal tells the person to do next."""

from __future__ import annotations

#: What the person does next, for every coding agent (the refusal reaches Claude Code and Codex alike).
NEXT_STEP_HINT = ("Remove the affected message or start a new conversation (Claude Code: /rewind or /clear; Codex: "
                  "start a new session)")
DENIED_HINT = f"{NEXT_STEP_HINT}, or ask your Octryx administrator."
UNFINISHED_HINT = (f"This request is too large or dense to check in time, so it was not sent to the model. "
                   f"{NEXT_STEP_HINT}.")
UNAVAILABLE_HINT = ("The content policies cannot be evaluated right now, so a request with this data is not sent. "
                    "Try again later or ask your Octryx administrator.")

__all__ = ["DENIED_HINT", "NEXT_STEP_HINT", "UNAVAILABLE_HINT", "UNFINISHED_HINT"]
