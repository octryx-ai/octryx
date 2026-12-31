"""Deterministic mirror boundary cases, independent of cluster access."""

import json
from unittest import TestCase, mock

from octryx_code_intelligence import delivery_git as adapter

HEAD = "1" * 40
BASE = "a" * 40
DEPLOYMENT = "2" * 40


class MirrorTests(TestCase):
    def test_ambiguous_prefix_is_not_resolved(self):
        with mock.patch.object(adapter, "_git", return_value=BASE + "\n" + BASE[:-1] + "b"):
            self.assertIsNone(adapter._resolve("source", HEAD, "build-aaaaaaa"))

    def test_only_ancestor_commits_can_supply_a_link(self):
        for ancestor, expected in ((BASE, BASE), (HEAD, None), (ValueError("unrelated"), None)):
            with mock.patch.object(adapter, "_git", side_effect=[BASE, "commit", ancestor]):
                self.assertEqual(adapter._resolve("source", HEAD, "build-aaaaaaa"), expected)

    def test_mismatched_controller_and_git_manifests_stop_collection(self):
        config = dict.fromkeys(
            "context namespace argo_namespace application parameter digest_parameter "
            "version_parameter job_prefix container image_repository".split(), "x")
        config.update(manifest="app.yaml", source_revision=HEAD)
        facts = dict(deployment_revision=DEPLOYMENT, source_tag="tag", desired_digest="digest", desired_version="v1")
        with (
            mock.patch.object(adapter, "collect", return_value=facts),
            mock.patch.object(adapter, "_git", side_effect=["false", "commit", "false", "commit"]),
            mock.patch.object(adapter, "_manifest", return_value=("tag", "other", "v1")),
            self.assertRaisesRegex(ValueError, "differ"),
        ):
            adapter.gather(config, "source", "deploy", json.loads)


class ManifestTests(TestCase):
    config = dict(application="app", argo_namespace="argo", namespace="jobs",
                  parameter="tag", digest_parameter="digest", version_parameter="version")

    def manifest(self, *extra):
        parameters = [dict(name=name, value=name + "-value") for name in ("tag", "digest", "version", *extra)]
        return json.dumps(dict(
            kind="Application", metadata=dict(name="app", namespace="argo"),
            spec=dict(destination=dict(server="https://kubernetes.default.svc", namespace="jobs"),
                      source=dict(helm=dict(parameters=parameters))),
        ))

    def test_the_supplied_loader_reads_the_manifest(self):
        self.assertEqual(adapter.manifest_parameters(self.manifest(), self.config, json.loads),
                         ("tag-value", "digest-value", "version-value"))

    def test_a_repeated_parameter_is_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            adapter.manifest_parameters(self.manifest("tag"), self.config, json.loads)

    def test_a_loader_error_never_quotes_the_manifest(self):
        load = mock.Mock(side_effect=RuntimeError("private manifest text"))
        with self.assertRaises(ValueError) as caught:
            adapter.manifest_parameters("text", self.config, load)
        self.assertEqual(str(caught.exception), "Invalid YAML")
        self.assertTrue(caught.exception.__suppress_context__)
