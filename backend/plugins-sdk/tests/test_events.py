"""The plugin event contract, runnable with the standard library alone."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, datetime

from octryx_plugins.events import (
    EVENT_INVALID,
    EVENT_TOO_LARGE,
    MAX_BODY_BYTES,
    MAX_ID,
    MAX_TEXT,
    TYPE_UNKNOWN,
    VERSION_UNSUPPORTED,
    PluginEventRefusedError,
    event_id,
    event_kind,
    event_version,
    parse_event_body,
    validate_event,
)
from octryx_plugins.events_version import VERSION_KEY

NOW = datetime(2026, 12, 1, tzinfo=UTC)
TRIGGER = {"type": "mail.received", "subject_kind": "mail", "fields": ["mailbox"]}


def _event(**overrides):
    return {"id": "msg-1", "type": "mail.received", "occurred_at": "2026-11-30T09:00:00+01:00",
            "subject": {"id": "subject-1"}, "data": {"title": "Printer down", "mailbox": "support"}, **overrides}


class EventContractTest(unittest.TestCase):
    def _refused(self, code, call, *args, **kwargs):
        with self.assertRaises(PluginEventRefusedError) as refused:
            call(*args, **kwargs)
        self.assertEqual(refused.exception.code, code)
        self.assertEqual(refused.exception.detail(),
                         {"state": "denied", "code": code, "message": refused.exception.message})
        return refused.exception

    def test_a_valid_event_is_normalized(self):
        event = validate_event([TRIGGER], _event(), now=NOW)
        self.assertEqual((event.id, event.type, event.schema_version), ("msg-1", "mail.received", 1))
        self.assertEqual((event.subject_kind, event.subject_id), ("mail", "subject-1"))
        self.assertEqual(event.occurred_at, datetime(2026, 11, 30, 8, tzinfo=UTC))
        self.assertEqual(event.data, {"title": "Printer down", "mailbox": "support"})

    def test_the_body_is_one_bounded_json_object(self):
        self.assertEqual(parse_event_body(json.dumps(_event()).encode()), _event())
        self.assertEqual(parse_event_body(b""), {})
        for raw in (b"[]", b"{", b'{"a": NaN}', b'{"a": -Infinity}', b"\xff"):
            self.assertEqual(self._refused(EVENT_INVALID, parse_event_body, raw).status, 422)
        self.assertEqual(self._refused(EVENT_TOO_LARGE, parse_event_body, b" " * (MAX_BODY_BYTES + 1)).status, 413)

    def test_an_overlong_event_id_is_refused_instead_of_cut_to_a_colliding_one(self):
        longest = "x" * MAX_ID
        self.assertEqual(event_id(_event(id=longest)), longest)
        self.assertEqual(event_id(_event(id=f" {longest} ")), longest)
        for tail in ("a", "b"):
            self._refused(EVENT_INVALID, event_id, _event(id=longest + tail))
            self._refused(EVENT_INVALID, validate_event, [TRIGGER], _event(id=longest + tail), now=NOW)

    def test_malformed_events_are_refused(self):
        for broken in ({"id": ""}, {"id": True}, {"id": None}, {"subject": {}}, {"subject": "x"}, {"data": ["x"]},
                       {"occurred_at": "yesterday"}, {"occurred_at": "2026-11-30T09:00:00"},
                       {"occurred_at": "2026-12-01T00:06:00Z"}, {"data": {"title": 1, "mailbox": 10 ** 4000,
                                                                          "status": 10 ** 4000, "lane": 10 ** 4000,
                                                                          "kind": 10 ** 4000, "link": 10 ** 4000}}):
            with self.subTest(fields=sorted(broken)):
                self._refused(EVENT_INVALID, validate_event, [TRIGGER], _event(**broken), now=NOW)

    def test_a_type_the_manifest_does_not_declare_is_refused_before_the_rest_is_read(self):
        self._refused(TYPE_UNKNOWN, validate_event, [TRIGGER], _event(type="mail.sent", id=""), now=NOW)
        self._refused(TYPE_UNKNOWN, validate_event, [], _event(), now=NOW)
        self.assertEqual(event_kind(_event()), "mail.received")

    def test_only_the_accepted_schema_versions_pass_and_the_version_is_stamped(self):
        upgraded = {**TRIGGER, "schema_version": 3, "accepts": [1]}
        self.assertNotIn(VERSION_KEY, validate_event([upgraded], _event(), now=NOW).data)
        event = validate_event([upgraded], _event(schema_version=3, data=None), now=NOW)
        self.assertEqual((event.schema_version, event.data), (3, {VERSION_KEY: 3}))
        self._refused(VERSION_UNSUPPORTED, validate_event, [upgraded], _event(schema_version=2), now=NOW)
        for value in (None, True, "2", 1.0, 0, 1001):
            self._refused(EVENT_INVALID, event_version, _event(schema_version=value))

    def test_data_keeps_only_flat_item_and_declared_fields(self):
        data = {"title": "t" * (MAX_TEXT + 5), "mailbox": None, "kind": {"nested": 1}, "raw": "x", "previous": "x",
                "truncated": True, "other": "x", VERSION_KEY: 9}
        event = validate_event([TRIGGER], _event(data=data), now=NOW)
        self.assertEqual(event.data, {"title": "t" * MAX_TEXT, "mailbox": None})


if __name__ == "__main__":
    unittest.main()
