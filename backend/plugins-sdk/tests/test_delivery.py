import unittest
from secrets import token_hex

from octryx_plugins.delivery import event_headers
from octryx_plugins.lifecycle import contribution_changes


class DeliveryTests(unittest.TestCase):
    def test_signature_binds_bytes_and_time_without_disclosing_the_key(self):
        secret = token_hex(32)
        body = b'{"id":"1"}'
        headers = event_headers(body, secret=secret, timestamp=10)
        self.assertEqual(headers["x-octryx-timestamp"], "10")
        self.assertNotIn(secret, str(headers))
        self.assertNotEqual(headers, event_headers(body + b" ", secret=secret, timestamp=10))
        self.assertNotEqual(headers["x-octryx-signature"],
                            event_headers(body, secret=secret, timestamp=11)["x-octryx-signature"])

    def test_invalid_inputs_are_not_signed(self):
        for stamp in (False, -1, 1.5, 10**12):
            with self.assertRaises(ValueError):
                event_headers(b"{}", secret=token_hex(), timestamp=stamp)
        with self.assertRaises(ValueError):
            event_headers(b"{}", secret="")

    def test_upgrade_and_rollback_preserve_kind_and_order(self):
        old = [("skill", "a"), ("workflow", "a")]
        new = [("role", "b"), ("skill", "a")]
        changes = contribution_changes(old, new)
        self.assertEqual(changes["kept"], [{"kind": "skill", "key": "a"}])
        self.assertEqual(changes["added"], [{"kind": "role", "key": "b"}])
        self.assertEqual(changes["dropped"], contribution_changes(new, old)["added"])
