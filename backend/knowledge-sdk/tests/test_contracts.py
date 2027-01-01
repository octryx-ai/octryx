import json
import unittest
from dataclasses import replace
from importlib.metadata import requires
from uuid import uuid4

from octryx_knowledge import EvidenceRef, Resolution
from octryx_knowledge.schema import SchemaRules


class ContractTests(unittest.TestCase):
    def test_reference_round_trip(self):
        self.assertFalse(requires("octryx-knowledge"))
        ref = EvidenceRef("source", str(uuid4()), 1, 0, 10)
        copy = EvidenceRef(**json.loads(json.dumps(ref.to_dict())))
        self.assertEqual(ref.resolve_against(copy), Resolution.CURRENT)
        for other in (
            None,
            replace(ref, revision_id=str(uuid4())),
            replace(ref, char_start=1),
            replace(ref, source_id="other"),
            replace(ref, span_ordinal=2),
        ):
            self.assertEqual(ref.resolve_against(other), Resolution.UNAVAILABLE)
        with self.assertRaises(ValueError):
            replace(ref, span_ordinal=True)
        with self.assertRaises(ValueError):
            replace(ref, char_start=-1)

    def test_closed_rules_are_directional(self):
        rules = SchemaRules.parse({"relations": [["File", "contains", "Section"]]})
        self.assertEqual(rules.classify("File", "contains", "Section"), "allowed")
        self.assertEqual(rules.classify("Section", "contains", "File"), "violation")
        self.assertEqual(SchemaRules().classify("File", "contains", "Section"), "unconstrained")

    def test_cycle(self):
        with self.assertRaises(ValueError):
            SchemaRules.parse({"broader": [["A", "B"], ["B", "c"], ["C", "a"]]})

    def test_observation_cutoff_does_not_infer_current_validity(self):
        from datetime import date

        from octryx_knowledge.assessment import assess

        fields = dict(valid_from=None, valid_through=None, validity="not_assessed",
                      recorded_after_cutoff=False, date_state="recorded")
        rows = [
            dict(fields, evidence_key="a:1", signals=["choice"], recorded_on="2025-01-01"),
            dict(fields, evidence_key="a:2", signals=["supersession"], recorded_on="2025-02-01"),
        ]
        before = assess(rows, {"a": 0}, as_of=None, observed_on=date(2025, 1, 15))
        after = assess(rows, {"a": 0}, as_of=None, observed_on=date(2025, 2, 15))
        self.assertEqual(before["validity_state"], "unresolved")
        self.assertEqual(after["validity_state"], "withdrawal_reported")
