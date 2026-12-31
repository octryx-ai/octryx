"""A watch only changes one named sample object, never cluster workloads."""

import json
from unittest import TestCase, mock

from octryx_code_intelligence import delivery_channel as channel


class ChannelTests(TestCase):
    def setUp(self):
        self.key = "b" * 64
        self.doc = dict(metadata={"resourceVersion": "11", "annotations": {"octryx.io/target": self.key}})
        namespace = mock.patch.object(channel, "_NAMESPACE")
        namespace.start().read_text.return_value = "team"
        self.addCleanup(namespace.stop)

    def test_bounds_and_binding(self):
        with mock.patch.object(channel, "_get", return_value=json.dumps(self.doc)):
            self.assertEqual(channel.read_channel(self.key), ([], "11"))
            with self.assertRaises(ValueError):
                channel.read_channel("a" * 64)
            with self.assertRaises(ValueError):
                channel.read_channel("../other")

    def test_write_is_conditional_and_scoped_to_the_channel(self):
        sample = {"observed_at": "2026-01-04T00:00:00Z"}
        with (
            mock.patch.object(channel, "collect_cluster", return_value=sample),
            mock.patch.object(channel, "_get", return_value=json.dumps(self.doc)),
            mock.patch.object(channel, "_token", return_value=""),
            mock.patch.object(channel, "_tls_context"),
            mock.patch.object(channel.http.client, "HTTPSConnection") as factory,
        ):
            client = factory.return_value
            client.getresponse.return_value.status = 409
            with self.assertRaises(ValueError):
                channel.publish({}, self.key)
            call = client.request.call_args
            self.assertEqual(call.args, ("PATCH", "/api/v1/namespaces/team/configmaps/delivery-" + self.key[:40]))
            data = json.loads(call.kwargs["body"])
            self.assertEqual(data["metadata"], {"resourceVersion": "11"})
            self.assertEqual(json.loads(data["data"]["history.json"]), [sample])
            client.close.assert_called_once()
