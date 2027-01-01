from datetime import UTC, datetime, timedelta
from unittest import TestCase

from octryx_workflow import Checkpoint, lease_active


class RecoveryTests(TestCase):
    def test_expiry_uses_instants_and_an_exclusive_deadline(self):
        start = datetime.fromisoformat("2026-01-01T10:00:00-02:00")
        deadline = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
        duration = timedelta(minutes=5)
        self.assertFalse(lease_active(start, deadline, duration))
        self.assertTrue(lease_active(start, deadline - timedelta(microseconds=1), duration))
        with self.assertRaises(ValueError):
            lease_active(start, deadline, timedelta(0))

    def test_every_claim_field_and_pinned_fact_must_match(self):
        facts = {"version": 1, "item": {"revision": 2}, "optional": None}
        held = Checkpoint("r", "work#1", "claim", 3, "work", 1, facts)
        current = dict(run_id="r", state_version=3, active=True, node_id="work", entry=1, token="claim", facts=facts)
        self.assertEqual(held.changes(**current), [])
        for field, value in (("run_id", "s"), ("state_version", 4), ("active", False), ("node_id", "other"),
                             ("entry", True), ("token", "other")):
            self.assertTrue(held.changes(**{**current, field: value}))
        facts["item"]["revision"] = 3
        facts["version"] = True
        del facts["optional"]
        self.assertEqual(held.changes(**current), ["fact:version", "fact:item", "fact:optional"])
