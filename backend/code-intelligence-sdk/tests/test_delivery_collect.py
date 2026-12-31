"""Delivery collection from mocked kubectl responses."""

import json
import subprocess
import unittest
from datetime import UTC, datetime
from unittest import mock

from octryx_code_intelligence.delivery_collect import InputError, collect

SECRET = "do-not-leak-this"
REPOSITORY = "registry.example.com:5000/team/service"
REVISION = "a" * 40
DIGEST = "sha256:" + "b" * 64
OTHER_DIGEST = "sha256:" + "c" * 64
CONFIG = {
    "context": "example-context",
    "namespace": "workload",
    "argo_namespace": "argo",
    "application": "service",
    "parameter": "source.tag",
    "digest_parameter": "image.digest",
    "version_parameter": "image.tag",
    "job_prefix": "service-migrate-",
    "container": "migrate",
    "image_repository": REPOSITORY,
}
KEYS = {
    "deployment_revision", "sync_status", "source_tag", "desired_digest", "desired_version",
    "observed_version", "observed_digest", "job_status", "completed_at", "observed_at",
}  # fmt: skip


def application() -> dict:
    parameters = {"source.tag": "abc1234", "image.digest": DIGEST, "image.tag": "1.2.0", "password": SECRET}
    return {
        "kind": "Application",
        "metadata": {"name": "service", "namespace": "argo", "annotations": {"note": SECRET}},
        "spec": {
            "destination": {"namespace": "workload", "server": "https://kubernetes.default.svc"},
            "source": {"helm": {"parameters": [{"name": key, "value": value} for key, value in parameters.items()]}},
        },
        "status": {"sync": {"status": "Synced", "revision": REVISION}},
    }


def job(version="1.2.0", *, hour=10, state="Complete", **changes) -> dict:
    status = {"conditions": [{"type": state, "status": "True", "message": SECRET}]} if state else {}
    if state == "Complete":
        status["completionTime"] = f"2026-01-02T{hour}:05:00Z"
    container = {
        "name": changes.get("container", "migrate"),
        "image": changes.get("image", f"{REPOSITORY}:{version}@{DIGEST}"),
        "env": [{"name": "PASSWORD", "value": SECRET}],
    }
    return {
        "metadata": {
            "name": changes.get("name", f"service-migrate-{version}"),
            "namespace": changes.get("namespace", "workload"),
            "creationTimestamp": f"2026-01-02T{hour}:00:00Z",
        },
        "spec": {"template": {"spec": {"containers": [{"name": "sidecar", "image": "other:1"}, container]}}},
        "status": status,
    }


def completed(document, code=0):
    stdout = document if isinstance(document, bytes) else json.dumps(document).encode()
    return subprocess.CompletedProcess([], code, stdout=stdout, stderr=SECRET.encode())


def runner(jobs=(), app=None):
    listing = {"kind": "List", "metadata": {"resourceVersion": ""}, "items": list(jobs)}
    return mock.Mock(side_effect=[completed(app or application()), completed(listing)])


class CollectTests(unittest.TestCase):
    def assert_rejected(self, run, config=CONFIG):
        with self.assertRaises(InputError) as caught:
            collect(config, run=run)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertIsNone(caught.exception.__context__)

    def test_returns_only_the_allowed_scalars(self):
        result = collect(CONFIG, run=runner([job()]))
        self.assertEqual(set(result), KEYS)
        self.assertNotIn(SECRET, json.dumps(result))
        observed_at = datetime.fromisoformat(result.pop("observed_at"))
        self.assertEqual(observed_at.utcoffset(), UTC.utcoffset(None))
        self.assertEqual(
            result,
            {
                "deployment_revision": REVISION,
                "sync_status": "Synced",
                "source_tag": "abc1234",
                "desired_digest": DIGEST,
                "desired_version": "1.2.0",
                "observed_version": "1.2.0",
                "observed_digest": DIGEST,
                "job_status": "completed",
                "completed_at": "2026-01-02T10:05:00Z",
            },
        )

    def test_commands_are_explicit_and_read_only(self):
        run = runner([job()])
        collect(CONFIG, run=run)
        commands = [call.args[0] for call in run.call_args_list]
        prefix = ["kubectl", "--context=example-context"]
        options = ["--request-timeout=30s", "get"]
        self.assertEqual(
            commands,
            [
                [*prefix, "--namespace=argo", *options, "applications.argoproj.io", "service", "--output=json"],
                [*prefix, "--namespace=workload", *options, "jobs.batch", "--output=json"],
            ],
        )
        for call in run.call_args_list:
            self.assertIs(call.kwargs["shell"], False)
            self.assertGreater(call.kwargs["timeout"], 0)

    def test_latest_job_wins_over_latest_success(self):
        jobs = [job("1.3.0", hour=12, state="Failed"), job("1.2.0", hour=11), job("1.1.0", hour=10)]
        result = collect(CONFIG, run=runner(jobs))
        self.assertEqual(
            (result["observed_version"], result["job_status"], result["completed_at"]), ("1.3.0", "failed", None)
        )

    def test_only_a_tie_for_the_latest_job_is_ambiguous(self):
        self.assert_rejected(runner([job("1.2.0"), job("1.3.0", state="Failed")]))
        result = collect(CONFIG, run=runner([job("1.1.0"), job("1.2.0"), job("1.3.0", hour=11)]))
        self.assertEqual(result["observed_version"], "1.3.0")

    def test_unrelated_jobs_are_excluded(self):
        unrelated = [
            job("9", hour=20, namespace="other"),
            job("9", hour=20, container="other"),
            job("9", hour=20, image=f"{REPOSITORY}-extra:9"),
            job("9", hour=20, image="mirror.example.com/team/service:9"),
            job("9", hour=20, name="other-9"),
        ]
        self.assertEqual(collect(CONFIG, run=runner([*unrelated, job()]))["observed_version"], "1.2.0")
        result = collect(CONFIG, run=runner(unrelated))
        observed = [result[key] for key in ("observed_version", "observed_digest", "job_status", "completed_at")]
        self.assertEqual(observed, [None, None, "unknown", None])

    def test_inconsistent_newer_job_cannot_fall_back_to_old_job(self):
        with self.assertRaises(InputError):
            collect(CONFIG, run=runner([job(), job("9", hour=20, name="service-migrate-extra-9")]))

    def test_observed_digest_is_never_copied_from_the_desired_one(self):
        result = collect(CONFIG, run=runner([job(image=f"{REPOSITORY}:1.2.0")]))
        self.assertIsNone(result["observed_digest"])
        result = collect(CONFIG, run=runner([job(image=f"{REPOSITORY}:1.2.0@{OTHER_DIGEST}")]))
        self.assertEqual((result["desired_digest"], result["observed_digest"]), (DIGEST, OTHER_DIGEST))

    def test_job_states(self):
        def condition(kind, status="True"):
            return {"type": kind, "status": status}

        cases = [
            ({}, "pending"),
            ({"active": 1}, "pending"),
            ({"conditions": [condition("Suspended")]}, "pending"),
            ({"conditions": [condition("Failed", "False")]}, "pending"),
            ({"conditions": [condition("Complete", "Unknown")]}, "unknown"),
            ({"conditions": [condition("Complete"), condition("Failed")]}, "unknown"),
        ]
        for status, expected in cases:
            with self.subTest(status=status):
                result = collect(CONFIG, run=runner([job() | {"status": status}]))
                self.assertEqual((result["job_status"], result["completed_at"]), (expected, None))

    def test_malformed_matching_jobs_are_rejected(self):
        no_time = job()
        del no_time["metadata"]["creationTimestamp"]
        bad_time = job()
        bad_time["metadata"]["creationTimestamp"] = SECRET
        no_completion = job()
        del no_completion["status"]["completionTime"]
        cases = {
            "no creation time": no_time,
            "bad creation time": bad_time,
            "no completion time": no_completion,
            "untagged image": job(image=f"{REPOSITORY}@{DIGEST}"),
            "bad digest": job(image=f"{REPOSITORY}:1.2.0@{SECRET}"),
            "bad condition": job() | {"status": {"conditions": [{"type": "Complete", "status": SECRET}]}},
            "not an object": SECRET,
        }
        for name, item in cases.items():
            with self.subTest(name):
                self.assert_rejected(runner([item]))

    def test_mismatched_or_malformed_applications_are_rejected(self):
        changes = {
            "kind": lambda app: app.update(kind="Other"),
            "name": lambda app: app["metadata"].update(name="other"),
            "argo namespace": lambda app: app["metadata"].update(namespace="other"),
            "destination": lambda app: app["spec"]["destination"].update(namespace="other"),
            "multiple sources": lambda app: app["spec"].update(sources=[{}]),
            "no source": lambda app: app["spec"].pop("source"),
            "short revision": lambda app: app["status"]["sync"].update(revision="abc1234"),
            "sync status": lambda app: app["status"]["sync"].update(status=SECRET),
            "no status": lambda app: app.pop("status"),
            "duplicate parameter": lambda app: app["spec"]["source"]["helm"]["parameters"].append(
                {"name": "image.tag", "value": "2"}
            ),
            "missing parameters": lambda app: app["spec"]["source"]["helm"].update(parameters=[]),
        }
        for name, change in changes.items():
            with self.subTest(name):
                app = application()
                change(app)
                self.assert_rejected(runner([job()], app))

    def test_a_parameter_with_an_unexpected_value_is_not_returned(self):
        self.assert_rejected(runner([job()]), CONFIG | {"digest_parameter": "password"})

    def test_kubectl_failures_do_not_leak_output(self):
        secret = SECRET.encode()
        failures = {
            "exit code": [completed(application(), code=1)],
            "not JSON": [completed(secret)],
            "not UTF-8": [completed(b"\xff" + secret)],
            "not an object": [completed([SECRET])],
            "missing binary": FileNotFoundError(SECRET),
            "timeout": subprocess.TimeoutExpired(["kubectl"], 1, output=secret, stderr=secret),
            "jobs exit code": [completed(application()), completed({}, code=1)],
            "wrong list kind": [completed(application()), completed({"kind": "Status", "items": []})],
            "no items": [completed(application()), completed({"kind": "List"})],
            "partial list": [
                completed(application()),
                completed({"kind": "List", "metadata": {"continue": "next"}, "items": []}),
            ],
        }
        for name, effect in failures.items():
            with self.subTest(name):
                self.assert_rejected(mock.Mock(side_effect=effect))

    def test_invalid_config_never_reaches_kubectl(self):
        cases = [
            {key: value for key, value in CONFIG.items() if key != "context"},
            CONFIG | {"extra": "value"},
            CONFIG | {"context": ""},
            CONFIG | {"context": "--kubeconfig=other"},
            CONFIG | {"application": "--all"},
            CONFIG | {"namespace": "workload\n"},
            CONFIG | {"container": None},
            CONFIG | {"job_prefix": "service-migrate"},
            CONFIG | {"image_repository": f"{REPOSITORY}:1.2.0"},
            CONFIG | {"image_repository": f"{REPOSITORY}@{DIGEST}"},
        ]
        for config in cases:
            with self.subTest(config=config):
                run = mock.Mock()
                self.assert_rejected(run, config)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
