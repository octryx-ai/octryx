import json
import unittest
from secrets import token_hex

from octryx_plugins import API_VERSION, PluginEventRefusedError, parse_manifest, prepare_event

KIND = "x" * 40


class AuthorTests(unittest.TestCase):
    def setUp(self):
        self.manifest = parse_manifest({
            "apiVersion": API_VERSION, "id": "example.queue", "version": "1.0.0",
            "publisher": "Example", "name": "Queue",
            "contributes": {"triggers": [{"type": KIND, "title": "Received", "subject_kind": "request"}]},
        })
        self.event = {"id": "delivery", "type": KIND, "occurred_at": "2026-01-01T01:00:00Z",
                      "subject": {"id": "entry"}, "data": {"title": "Überprüfung"}}

    def test_prepare_signs_exactly_the_returned_bytes(self):
        from octryx_plugins import event_headers

        secret = token_hex()
        raw, headers = prepare_event(self.manifest, self.event, secret=secret)
        self.assertEqual(json.loads(raw), self.event)
        self.assertEqual(headers, event_headers(raw, secret=secret, timestamp=int(headers["x-octryx-timestamp"])))

    def test_identity_fields_are_never_truncated(self):
        for patch in ({"type": KIND + "a"}, {"subject": {"id": "a" * 201}}):
            with self.subTest(field=next(iter(patch))), self.assertRaises(PluginEventRefusedError):
                prepare_event(self.manifest, self.event | patch, secret=token_hex())

    def test_unrepresentable_events_are_rejected_before_delivery(self):
        from octryx_plugins import parse_event_body, validate_event

        for raw in (b'{"id":"one","id":"two"}', b'{"n":1e999}', b'{"id":"\\ud800"}',
                    b'{"id":"\\u0000"}', b'{"n":' + b'[' * 2000 + b']' * 2000 + b'}'):
            with self.subTest(raw=raw[:20]), self.assertRaises(PluginEventRefusedError):
                parse_event_body(raw)
        for patch in ({"occurred_at": "0001-01-01T00:00:00+01:00"}, {"data": {"title": float("inf")}}):
            with self.subTest(field=next(iter(patch))), self.assertRaises(PluginEventRefusedError):
                validate_event(self.manifest.triggers, self.event | patch)
