"""Delivery warnings require direct evidence and respect the difference between a failed and a missing check."""

from unittest import TestCase

from octryx_code_intelligence.delivery_signals import delivery_signals


class DeliverySignalTests(TestCase):
    def setUp(self):
        self.row = dict(component="worker", environment="test", desired_version="2", job_version="1",
                        status="pod_completed", source_repository="a", deployment_repository="b",
                        manifest="app.yaml", deployment_revision="abc", desired_digest="d2",
                        manifest_changes=[dict(source_commit="def", digest="d2", version="2")],
                        job_status="completed", artifact_comparison="different_digest")
        self.report = dict(work_item_key="APP-5", workspace_id="w", work_item_id="a&b",
                           commits=[dict(commit="def")], delivery=[self.row], delivery_status="available")

    def test_drift_and_closure_are_independent(self):
        signal, = delivery_signals(self.report, closed=False)
        self.assertEqual(signal["kind"], "delivery_drift")
        self.assertNotIn("marked complete", signal["reason"])
        self.assertIn("a%26b", signal["href"])
        self.assertIn("def", signal["evidence"])
        self.row["artifact_comparison"] = "same_artifact"
        self.assertFalse(delivery_signals(self.report, closed=True))

    def test_failed_checks_take_priority(self):
        self.row.update(effect_status="failed", checks=[dict(id="duration", status="failed")])
        signal, = delivery_signals(self.report, closed=True)
        self.assertEqual(signal["kind"], "effect_failed")
        self.assertIn("duration", signal["evidence"])
        self.row.update(effect_status="unverified", artifact_comparison="same_artifact")
        signal, = delivery_signals(self.report, closed=True)
        self.assertEqual(signal["kind"], "effect_unknown")

    def test_historical_commit_cannot_be_blamed_for_a_later_artifact(self):
        self.row["desired_digest"] = "other"
        for status in ("completed", "failed", "pending"):
            self.row["job_status"] = status
            self.assertFalse(delivery_signals(self.report, closed=True))

    def test_unknown_is_not_failure(self):
        self.row.update(status="unverified", job_status="pending")
        self.assertFalse(delivery_signals(self.report, closed=False))
        self.assertEqual(delivery_signals(self.report, closed=True)[0]["kind"], "delivery_gap")
        self.row["job_status"] = "failed"
        self.assertEqual(delivery_signals(self.report, closed=False)[0]["kind"], "job_failed")
        self.report["commits"] = []
        self.assertFalse(delivery_signals(self.report, closed=True))
