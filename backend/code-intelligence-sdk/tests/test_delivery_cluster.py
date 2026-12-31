"""In-cluster delivery collection against a fake HTTPS connection."""

import io
import json
import os
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from octryx_code_intelligence import delivery_cluster
from octryx_code_intelligence.delivery_cluster import InputError, _ClusterReads, collect_cluster

SECRET = "do-not-leak-this"
TOKEN = "header.payload.signature"
REPOSITORY = "registry.example.com/team/service"
DIGEST = "sha256:" + "b" * 64
CONFIG = {
    "context": "in-cluster",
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
APPLICATION_PATH = "/apis/argoproj.io/v1alpha1/namespaces/argo/applications/service"
JOBS_PATH = "/apis/batch/v1/namespaces/workload/jobs"
PODS_PATH = "/api/v1/namespaces/workload/pods?labelSelector=job-name%3Dservice-migrate-1.2.0"
OPTIONS = {"shell": False, "check": False, "stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 60}


def application() -> dict:
    parameters = {"source.tag": "abc1234", "image.digest": DIGEST, "image.tag": "1.2.0", "password": SECRET}
    return {
        "kind": "Application",
        "metadata": {"name": "service", "namespace": "argo"},
        "spec": {
            "destination": {"namespace": "workload", "server": "https://kubernetes.default.svc"},
            "source": {"helm": {"parameters": [{"name": key, "value": value} for key, value in parameters.items()]}},
        },
        "status": {"sync": {"status": "Synced", "revision": "a" * 40}},
    }


def jobs(state="Complete") -> dict:
    job = {
        "metadata": {
            "name": "service-migrate-1.2.0",
            "namespace": "workload",
            "uid": "job-uid",
            "creationTimestamp": "2026-01-02T10:00:00Z",
        },
        "spec": {"template": {"spec": {"containers": [{"name": "migrate", "image": f"{REPOSITORY}:1.2.0"}]}}},
        "status": {"conditions": [{"type": state, "status": "True"}], "completionTime": "2026-01-02T10:05:00Z"},
    }
    return {"kind": "JobList", "metadata": {}, "items": [job]}


def pods() -> dict:
    status = {"name": "migrate", "imageID": f"{REPOSITORY}@{DIGEST}", "state": {"terminated": {"exitCode": 0}}}
    owner = {"kind": "Job", "controller": True, "uid": "job-uid"}
    pod = {
        "metadata": {"namespace": "workload", "ownerReferences": [owner]},
        "status": {"phase": "Succeeded", "containerStatuses": [status]},
    }
    return {"kind": "PodList", "metadata": {}, "items": [pod]}


def response(document, status=200):
    body = document if isinstance(document, bytes) else json.dumps(document).encode()
    return mock.Mock(status=status, read1=io.BytesIO(body).read1)


def command(namespace, *target):
    prefix = ["kubectl", "--context=in-cluster", f"--namespace={namespace}", "--request-timeout=30s", "get"]
    return [*prefix, *target, "--output=json"]


class ClusterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.token = Path(directory.name) / "token"
        self.token.write_text(TOKEN + "\n")
        self.connect = mock.Mock()
        self.connection = self.connect.return_value
        self.load_ca = mock.Mock()
        for patch in (
            mock.patch.object(delivery_cluster, "TOKEN_PATH", str(self.token)),
            mock.patch.object(delivery_cluster.http.client, "HTTPSConnection", self.connect),
            mock.patch.object(ssl.SSLContext, "load_verify_locations", self.load_ca),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def serve(self, *responses):
        self.connection.getresponse.side_effect = responses

    def paths(self):
        return [call.args[1] for call in self.connection.request.call_args_list]

    def assert_rejected(self, config=CONFIG):
        with self.assertRaises(InputError) as caught:
            collect_cluster(config)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertIsNone(caught.exception.__context__)
        return str(caught.exception)

    def test_collects_the_same_facts_with_three_reads(self):
        self.serve(response(application()), response(jobs()), response(pods()))
        result = collect_cluster(CONFIG)
        self.assertIsNotNone(result.pop("observed_at"))
        self.assertEqual(
            result,
            {
                "deployment_revision": "a" * 40,
                "sync_status": "Synced",
                "source_tag": "abc1234",
                "desired_digest": DIGEST,
                "desired_version": "1.2.0",
                "observed_version": "1.2.0",
                "observed_digest": None,
                "job_status": "completed",
                "job_uid": "job-uid",
                "completed_at": "2026-01-02T10:05:00Z",
                "runtime_digest": DIGEST,
            },
        )
        self.assertEqual(self.paths(), [APPLICATION_PATH, JOBS_PATH, PODS_PATH])
        for call in self.connection.request.call_args_list:
            self.assertEqual(call.args[0], "GET")
            self.assertEqual(call.kwargs["headers"]["Authorization"], f"Bearer {TOKEN}")
        self.assertEqual(self.connection.close.call_count, 3)

    def test_pods_are_read_only_for_a_completed_job(self):
        self.serve(response(application()), response(jobs(state="Failed")))
        self.assertIsNone(collect_cluster(CONFIG)["runtime_digest"])
        self.assertEqual(self.paths(), [APPLICATION_PATH, JOBS_PATH])

    def test_connection_is_pinned_and_verified(self):
        environment = {
            "HTTPS_PROXY": "http://proxy.example.com:3128",
            "KUBERNETES_SERVICE_HOST": "other.example.com",
            "SSLKEYLOGFILE": str(self.token.parent / "keys"),
        }
        self.serve(response(application()), response(jobs()), response(pods()))
        with mock.patch.dict(os.environ, environment):
            collect_cluster(CONFIG)
        for call in self.connect.call_args_list:
            self.assertEqual(call.args, ("kubernetes.default.svc", 443))
            self.assertGreater(call.kwargs["timeout"], 0)
            context = call.kwargs["context"]
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            self.assertIsNone(context.keylog_filename)
        self.load_ca.assert_called_with(cafile=delivery_cluster.CA_PATH)
        self.connection.set_tunnel.assert_not_called()

    def test_non_200_responses_are_not_followed_or_quoted(self):
        for status in (201, 302, 307, 401, 403, 500):
            with self.subTest(status=status):
                self.connection.request.reset_mock()
                self.serve(response(SECRET.encode(), status))
                self.assertIn(f"HTTP {status}", self.assert_rejected())
                self.assertEqual(self.paths(), [APPLICATION_PATH])

    def test_transport_errors_do_not_leak(self):
        errors = (OSError(SECRET), TimeoutError(SECRET), ssl.SSLError(SECRET))
        for error in (*errors, delivery_cluster.http.client.BadStatusLine(SECRET)):
            with self.subTest(type(error).__name__):
                self.connection.close.reset_mock()
                self.serve(error)
                self.assert_rejected()
                self.connection.close.assert_called_once_with()

    def test_size_and_time_are_bounded(self):
        with mock.patch.object(delivery_cluster, "MAX_OUTPUT_BYTES", 10):
            self.serve(response(application()))
            self.assertIn("too large", self.assert_rejected())
        self.serve(response(application()))
        with mock.patch.object(delivery_cluster.time, "monotonic", side_effect=[0, 61]):
            self.assertIn("timed out", self.assert_rejected())

    def test_malformed_responses_are_rejected_without_content(self):
        no_uid = jobs()
        del no_uid["items"][0]["metadata"]["uid"]
        bad_pod = {"items": [{SECRET: SECRET}]}
        cases = {
            "not JSON": [response(SECRET.encode())],
            "no Job uid": [response(application()), response(no_uid)],
            "bad Pod": [response(application()), response(jobs()), response(bad_pod)],
        }
        for name, responses in cases.items():
            with self.subTest(name):
                self.serve(*responses)
                self.assert_rejected()

    def test_bad_credentials_never_open_a_connection(self):
        for value in ("", "two words", f"{SECRET}\r\nX-Other: 1", "x" * 20_000, "t\u00f6ken"):
            with self.subTest(value=value[:20]):
                self.token.write_text(value, encoding="utf-8")
                self.assertIn("token", self.assert_rejected())
        self.token.unlink()
        self.assertIn("token", self.assert_rejected())
        self.token.write_text(TOKEN)
        self.load_ca.side_effect = ssl.SSLError(SECRET)
        self.assertIn("CA", self.assert_rejected())
        self.connect.assert_not_called()

    def test_only_collector_config_keys_are_accepted(self):
        missing = {key: value for key, value in CONFIG.items() if key != "context"}
        for config in (missing, CONFIG | {"host": "other"}, CONFIG | {"namespace": "../argo"}, None):
            with self.subTest(config=config):
                self.assert_rejected(config)
        self.connect.assert_not_called()

    def test_adapter_refuses_every_other_command(self):
        app = command("argo", "applications.argoproj.io", "service")
        listing = command("workload", "jobs.batch")
        selector = "job-name=service-migrate-1.2.0"
        cases = [
            (0, listing),
            (0, command("workload", "applications.argoproj.io", "service")),
            (0, command("argo", "applications.argoproj.io", "other")),
            (0, command("argo", "secrets", "service")),
            (0, [*app, "--watch"]),
            (0, " ".join(app)),
            (1, app),
            (1, command("argo", "jobs.batch")),
            (1, command("workload", "secrets")),
            (2, listing),
            (2, command("workload", "pods")),
            (2, command("argo", "pods", "-l", selector)),
            (2, command("workload", "secrets", "-l", selector)),
            (2, command("workload", "pods", "-l", "job-name=other-1")),
            (2, command("workload", "pods", "-l", "job-name=service-migrate-")),
            (2, command("workload", "pods", "-l", selector + ",app=other")),
            (2, command("workload", "pods", "-l", selector + "&watch=true")),
            (3, command("workload", "pods", "-l", selector)),
        ]
        for step, attempt in cases:
            with self.subTest(step=step, command=attempt):
                reads = _ClusterReads(CONFIG)
                reads._step = step
                with self.assertRaises(InputError):
                    reads(attempt, **OPTIONS)
        with self.assertRaises(InputError):
            _ClusterReads(CONFIG)(app, **OPTIONS | {"shell": True})
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
