"""Runtime receipts, independent checks and freshness must all refer to the same change."""

from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from octryx_code_intelligence.delivery_proof import assess, execution, measure
from octryx_code_intelligence.delivery_watch import MAX_HISTORY, read_history, refresh


class EvidenceTests(TestCase):
    def setUp(self):
        self.now = datetime.now(UTC)
        self.sha = "a" * 40
        self.binding = dict(job_uid="job", runtime_digest="sha256:" + "b" * 64,
                            completed_at=(self.now - timedelta(minutes=3)).isoformat())
        self.trace = dict(status="pod_completed", **self.binding)
        self.receipt = execution([f"Commit ID: {self.sha}", "ref executed successfully (1 statement executed)"],
                                 change_id="ref")
        self.check = dict(change_commit=self.sha, id="duration", kind="outcome", min=0, max=100, unit="ms")
        self.sample = dict(id="duration", change_commit=self.sha, binding=self.binding,
                           observed_at=self.now.isoformat(),
                           value=48, unit="ms")
        self.policy = dict(change_commit=self.sha, binding=self.binding, checks=[self.check],
                           samples=[self.sample], execution=self.receipt)

    def evaluate(self, **overrides):
        return assess(self.trace, {**self.policy, **overrides}, commits={self.sha},
                      build=dict(status="verified", commit=self.sha), now=self.now)

    def test_policy_requires_the_right_change_and_successful_execution(self):
        self.assertTrue(self.evaluate()["effect_verified"])
        for receipt in ({}, dict(self.receipt, status="failed"), dict(self.receipt, commit="e" * 40)):
            self.assertFalse(self.evaluate(execution=receipt)["effect_verified"])
        self.assertFalse(self.evaluate(change_commit="f" * 40)["effect_verified"])
        self.assertFalse(self.evaluate(checks=[dict(self.check, change_commit="f" * 40)])["effect_verified"])
        self.assertFalse(self.evaluate(checks=[])["effect_verified"])
        self.assertFalse(self.evaluate(samples=[self.sample, self.sample])["effect_verified"])

    def test_stale_wrong_or_unrelated_samples_do_not_prove_effects(self):
        for changes in (dict(binding={}), dict(unit="s"), dict(value=float("nan")), dict(value=True),
                        dict(observed_at=(self.now - timedelta(hours=1)).isoformat()), dict(change_commit="b" * 40),
                        dict(observed_at=(self.now + timedelta(seconds=1)).isoformat())):
            self.assertFalse(self.evaluate(samples=[dict(self.sample, **changes)])["effect_verified"])
        self.assertEqual(self.evaluate(samples=[dict(self.sample, value=101)])["checks"][0]["status"], "failed")
        self.trace["status"] = "stale"
        self.assertFalse(self.evaluate()["effect_verified"])

    def test_structural_check_alone_never_proves_effect(self):
        result = self.evaluate(checks=[dict(self.check, kind="index")], samples=[dict(self.sample, status="passed")])
        self.assertEqual(result["checks"][0]["status"], "passed")
        self.assertFalse(result["effect_verified"])

    def test_conflicting_or_duplicate_logs(self):
        lines = [f"Commit ID: {self.sha}", "ref executed successfully (1 statement executed)"]
        for extra in (lines[0], lines[1], "ref failed"):
            self.assertFalse(execution([*lines, extra], change_id="ref"))


class ProducerContractTests(EvidenceTests):
    """Rerun the base cases with a declared producer and window, then check what the contract adds."""

    def setUp(self):
        super().setUp()
        self.check.update(source="metrics/latency", window_seconds=60)
        self.sample["source"] = "metrics/latency"

    def status(self, check=None, *samples):
        result = self.evaluate(checks=[{**self.check, **(check or {})}], samples=list(samples) or [self.sample])
        row, = result["checks"]
        self.assertEqual(result["effect_verified"], row["status"] == "passed")
        return row["status"]

    def without(self, record, key):
        return {k: v for k, v in record.items() if k != key}

    def observed(self, seconds):
        return dict(self.sample, observed_at=(self.now - timedelta(seconds=seconds)).isoformat())

    def test_source_must_be_present_and_match_exactly(self):
        self.assertEqual(self.status(), "passed")
        self.assertEqual(self.status(None, self.without(self.sample, "source")), "unknown")
        for source in ("other", "Metrics/latency", "metrics/latency ", "", None, 1, ["metrics/latency"]):
            with self.subTest(source=source):
                self.assertEqual(self.status(None, dict(self.sample, source=source)), "unknown")

    def test_malformed_source_is_unknown_even_when_both_sides_agree(self):
        for source in ("", " ", "a b", "a\n", "a" * 257, None, 1, True, ["a"]):
            with self.subTest(source=source):
                self.assertEqual(self.status(dict(source=source), dict(self.sample, source=source)), "unknown")

    def test_change_under_test_cannot_be_its_own_producer(self):
        for source in (self.sha, "job", self.binding["runtime_digest"], "ref"):
            with self.subTest(source=source):
                self.assertEqual(self.status(dict(source=source), dict(self.sample, source=source)), "unknown")

    def test_partial_configuration_never_falls_back_to_legacy(self):
        for key in ("source", "window_seconds"):
            with self.subTest(missing=key):
                result = self.evaluate(checks=[self.without(self.check, key)])
                self.assertEqual(result["checks"][0]["status"], "unknown")
                self.assertFalse(result["effect_verified"])
        self.assertEqual(self.status(dict(source=None, window_seconds=None)), "unknown")

    def test_window_accepts_only_integers_from_1_to_900(self):
        for seconds in (1, 900):
            self.assertEqual(self.status(dict(window_seconds=seconds)), "passed")
        for seconds in (0, -1, 901, 60.0, True, "60", None, float("nan"), float("inf")):
            with self.subTest(seconds=seconds):
                self.assertEqual(self.status(dict(window_seconds=seconds)), "unknown")

    def test_sample_expires_when_its_window_closes(self):
        self.assertEqual(self.status(None, self.observed(60)), "passed")
        self.assertEqual(self.status(None, self.observed(60.001)), "unknown")
        self.assertEqual(self.status(dict(window_seconds=120), self.observed(61)), "passed")
        self.assertEqual(self.status(None, self.observed(-1)), "unknown")

    def test_wide_window_does_not_admit_samples_from_before_completion(self):
        self.assertEqual(self.status(dict(window_seconds=900), self.observed(180)), "passed")
        self.assertEqual(self.status(dict(window_seconds=900), self.observed(181)), "unknown")

    def test_observation_time_must_be_aware(self):
        for at in (self.now.replace(tzinfo=None).isoformat(), "yesterday", None):
            self.assertEqual(self.status(None, dict(self.sample, observed_at=at)), "unknown")

    def test_unit_must_be_a_matching_nonblank_string(self):
        self.assertEqual(self.status(None, dict(self.sample, unit="s")), "unknown")
        self.assertEqual(self.status(None, self.without(self.sample, "unit")), "unknown")
        for unit in ("", " ", None, 1):
            self.assertEqual(self.status(dict(unit=unit), dict(self.sample, unit=unit)), "unknown")

    def test_thresholds_and_value_must_be_finite_numbers(self):
        for bad in (float("nan"), float("inf"), -float("inf"), True, "1", None, 10**400):
            with self.subTest(bad=str(bad)[:10]):
                self.assertEqual(self.status(dict(min=bad)), "unknown")
                self.assertEqual(self.status(dict(max=bad)), "unknown")
                self.assertEqual(self.status(None, dict(self.sample, value=bad)), "unknown")
        self.assertEqual(self.status(dict(min=100, max=0)), "unknown")
        for value, expected in ((0, "passed"), (100, "passed"), (-0.1, "failed"), (100.1, "failed")):
            self.assertEqual(self.status(None, dict(self.sample, value=value)), expected)

    def test_any_competing_sample_for_the_check_is_a_conflict(self):
        cases = {
            "duplicate": {},
            "conflicting": dict(value=500),
            "replayed": dict(binding=dict(self.binding, job_uid="old")),
            "foreign commit": dict(change_commit="b" * 40),
            "foreign source": dict(source="other"),
        }
        for name, changes in cases.items():
            extra = dict(self.sample, **changes)
            for samples in ((self.sample, extra), (extra, self.sample)):
                with self.subTest(name):
                    self.assertEqual(self.status(None, *samples), "unknown")

    def test_lone_replayed_or_foreign_sample_is_unknown(self):
        for changes in (dict(binding=dict(self.binding, job_uid="old")), dict(change_commit="b" * 40)):
            self.assertEqual(self.status(None, dict(self.sample, **changes)), "unknown")
        self.assertFalse(self.evaluate(samples=[])["effect_verified"])

    def test_samples_for_other_checks_do_not_conflict(self):
        self.assertEqual(self.status(None, self.sample, dict(self.sample, id="errors", source="other")), "passed")

    def test_every_outcome_keeps_its_own_producer(self):
        checks = [self.check, dict(self.check, id="errors", source="logs", window_seconds=10)]
        errors = dict(self.sample, id="errors", source="logs")
        self.assertTrue(self.evaluate(checks=checks, samples=[self.sample, errors])["effect_verified"])
        crossed = self.evaluate(checks=checks, samples=[self.sample, dict(errors, source="metrics/latency")])
        self.assertEqual([c["status"] for c in crossed["checks"]], ["passed", "unknown"])
        self.assertFalse(crossed["effect_verified"])

    def test_index_needs_no_producer_but_still_counts_when_declared(self):
        index = dict(id="idx", kind="index", change_commit=self.sha)
        sample = dict(self.without(self.sample, "source"), id="idx")
        for status, verified in (("passed", True), ("failed", False), ("unknown", False)):
            result = self.evaluate(checks=[self.check, index], samples=[self.sample, dict(sample, status=status)])
            self.assertEqual(result["checks"][1]["status"], status)
            self.assertEqual(result["effect_verified"], verified)


class LegacyPolicyTests(EvidenceTests):
    def test_undeclared_producer_keeps_previous_behaviour(self):
        foreign = dict(self.sample, binding=dict(self.binding, job_uid="old"))
        self.assertTrue(self.evaluate(samples=[foreign, self.sample])["effect_verified"])
        self.assertTrue(self.evaluate(samples=[dict(self.sample, source="anything")])["effect_verified"])

    def test_default_window_stays_15_minutes(self):
        completed = (self.now - timedelta(hours=1)).isoformat()
        for seconds, expected in ((900, "passed"), (901, "unknown")):
            sample = dict(self.sample, observed_at=(self.now - timedelta(seconds=seconds)).isoformat())
            self.assertEqual(measure(self.check, sample, completed=completed, now=self.now), expected)


def test_limited_history_and_no_replacement_on_error(tmp_path):
    path = tmp_path / "history.json"
    with patch("octryx_code_intelligence.delivery_watch.collect_cluster") as collect:
        for n in range(MAX_HISTORY + 2):
            collect.return_value = {"observed_at": f"{n:03d}"}
            refresh({}, path)
        assert len(read_history(path)) == MAX_HISTORY
        snapshot = path.read_bytes()
        try:
            refresh({}, path)
        except ValueError:
            pass
        assert snapshot == path.read_bytes()
