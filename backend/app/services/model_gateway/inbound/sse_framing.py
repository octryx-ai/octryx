"""Server-sent-event framing shared by the inbound relays and observers (``anthropic_stream``, ``responses_stream``,
the seat observers)."""

from __future__ import annotations

import json

_BOUNDARIES = (b"\r\n\r\n", b"\n\n")


def split_sse_event(buffer: bytes) -> tuple[bytes, bytes] | None:
    found: tuple[int, int] | None = None
    for boundary in _BOUNDARIES:
        index = buffer.find(boundary)
        if index >= 0 and (found is None or index < found[0]):
            found = (index, len(boundary))
    if found is None:
        return None
    end = found[0] + found[1]
    return buffer[:end], buffer[end:]


def sse_event_fields(raw: bytes) -> tuple[str, str]:
    name = ""
    data_lines: list[str] = []
    # Unicode separators inside a JSON string are payload. SSE only recognizes CR and LF.
    for line in raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip(" "))
    return name, "\n".join(data_lines)


# What a stream left without a closing blank line: its last event when the data arrived whole, nothing when it was cut.
def last_sse_event(raw: bytes) -> bytes:
    _name, data = sse_event_fields(raw)
    if data != "[DONE]":
        try:
            json.loads(data)
        except ValueError:
            return b""
    return raw.rstrip(b"\r\n") + b"\n\n"


__all__ = ["last_sse_event", "split_sse_event", "sse_event_fields"]
