"""Durable loop references must identify a single valid back edge."""

import unittest

from octryx_workflow import Edge, resumable_loop, validate_edges


class EdgeValidationTests(unittest.TestCase):
    def test_a_back_edge_requires_a_positive_integer_bound(self):
        for limit in (None, 0, -1, True):
            loop = Edge("again", "a", "a", kind="loop", max_iterations=limit)
            self.assertEqual([e.code for e in validate_edges(["a"], [loop])], ["unbounded_loop"])
            self.assertIsNone(resumable_loop(["a"], [loop], "again"))

    def test_only_unambiguous_loops_can_resume(self):
        path = [Edge("first", "a", "b"), Edge("second", "b", "c")]
        loop = Edge("again", "c", "a", kind="loop", max_iterations=2)
        edges = [*path, loop]
        self.assertEqual(validate_edges("abc", edges), [])
        self.assertIs(resumable_loop("abc", edges, "again"), loop)
        self.assertIsNone(resumable_loop("abc", edges, "absent"))
        self.assertIsNone(resumable_loop("abc", edges, "first"))
        self.assertIsNone(resumable_loop("abc", [*edges, loop], "again"))
        self.assertIsNone(resumable_loop("abc", [loop], "again"))

    def test_missing_endpoints_and_wrong_edge_kinds_are_reported_in_order(self):
        edges = [Edge("a", "a", "x"), Edge("a", "a", "b", kind="unknown"),
                 Edge("b", "a", "b", max_iterations=3), Edge("c", "a", "b", kind="loop", max_iterations=2)]
        self.assertEqual([e.code for e in validate_edges("ab", edges)], [
            "unknown_edge_node", "duplicate_edge_id", "edge_kind", "limit_on_next_edge", "loop_not_back_edge"])
