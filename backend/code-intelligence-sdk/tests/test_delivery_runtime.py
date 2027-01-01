"""A successful job on a requested image alone does not prove what ran."""

from datetime import UTC, datetime
from unittest import TestCase

from octryx_code_intelligence.delivery import correlate
from octryx_code_intelligence.delivery_pods import runtime_digest

DIGEST = "sha256:" + "b" * 64


def pod(uid="u", code=0, digest=DIGEST):
    return {
        "metadata": {"namespace": "preview", "ownerReferences": [{"kind": "Job", "controller": True, "uid": uid}]},
        "status": {"phase": "Succeeded", "containerStatuses": [
            {"name": "task", "imageID": "registry/app@" + digest, "state": {"terminated": {"exitCode": code}}}
        ]},
    }


class RuntimeTests(TestCase):
    def test_only_unambiguous_owned_successes(self):
        def read(*items):
            return runtime_digest({"items": items}, "preview", "task", "u")

        self.assertEqual(read(pod(), pod(uid="other")), DIGEST)
        self.assertIsNone(read(pod(uid="other")))
        self.assertIsNone(read(pod(code=2)))
        self.assertIsNone(read(pod(digest="latest")))
        self.assertIsNone(read(pod(), pod(digest="sha256:" + "a" * 64)))

    def test_job_spec_is_not_runtime_proof(self):
        now = datetime.now(UTC)
        row = dict(
            observed_digest=DIGEST, desired_digest=DIGEST, observed_version="v1", desired_version="v1",
            observed_at=now.isoformat(), history_incomplete=False, links=[dict(source_commit="s", digest=DIGEST)],
        )
        for state, digest in (("completed", None), ("pending", DIGEST), ("failed", DIGEST)):
            result = correlate(dict(row, job_status=state, runtime_digest=digest), {"s"}, now=now)
            self.assertEqual(result["status"], "unverified")
            self.assertEqual(result["artifact_comparison"], "unknown")
            self.assertFalse(result["effect_verified"])
        result = correlate(dict(row, job_status="completed", runtime_digest="sha256:" + "c" * 64), {"s"}, now=now)
        self.assertEqual(result["artifact_comparison"], "different_digest")
        self.assertEqual(result["commit_attribution"], "unknown")
