"""A filename alone can suggest what to inspect, never a deployment edge."""

import unittest

from octryx_code_intelligence.deployment import configuration_report
from octryx_code_intelligence.runtime_gaps import runtime_reference_gaps


class CandidateTests(unittest.TestCase):
    def test_same_filename_does_not_prove_a_mount(self):
        for prefix in ("/srv", "${ROOT}"):
            files = {"config.ini": f"load={prefix}/item.json", "a/item.json": ""}
            gap, = runtime_reference_gaps(files).gaps
            self.assertEqual((gap.reason, gap.candidates), ("filename_only", ("a/item.json",)))
            self.assertEqual(configuration_report(files)[1].unresolved, 1)

    def test_no_filename_hint_for_traversal_or_explicit_binding(self):
        files = {"config.ini": "load=/srv/item.json\nother=/opt/../item.json", "a/item.json": ""}
        report = runtime_reference_gaps(files, runtime_roots={"/srv": "b"})
        self.assertEqual([row.candidates for row in report.gaps], [(), ()])
