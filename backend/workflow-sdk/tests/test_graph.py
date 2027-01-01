"""Run against the installed SDK, including in an environment with no backend."""

import unittest

from octryx_workflow import Edge, ancestors, select_exit, topological_order


class GraphTests(unittest.TestCase):
    def test_order_preserves_ready_queue_and_edge_order(self):
        edges = [Edge("b", "a", "b"), Edge("c", "a", "c"), Edge("also", "a", "b")]
        self.assertEqual(topological_order(["a", "c", "b", "d"], edges), ["a", "d", "c", "b"])

    def test_explicit_loops_do_not_create_forward_cycles(self):
        edges = [Edge("ab", "a", "b"), Edge("bc", "b", "c"), Edge("again", "c", "a", kind="loop")]
        self.assertEqual(topological_order("abc", edges), list("abc"))
        self.assertEqual(ancestors("b", edges), {"a"})
        self.assertEqual(ancestors("c", edges), {"a", "b"})
        self.assertIsNone(topological_order("abc", [*edges, Edge("back", "b", "a")]))

    def test_dangling_edges_are_left_to_definition_validation(self):
        self.assertEqual(topological_order(["a"], [Edge("missing", "x", "a"), Edge("bad", "a", "z")]), ["a"])
        self.assertEqual(topological_order([], []), [])

    def test_named_results_do_not_fall_back_to_unconditional_edges(self):
        plain = Edge("default", "a", "b")
        named = Edge("match", "a", "c", when="ok")
        edges = [Edge("other", "b", "a", when="ok"), plain, named]
        self.assertIs(select_exit(edges, "a", None), plain)
        self.assertIs(select_exit(edges, "a", "ok"), named)
        self.assertIsNone(select_exit(edges, "a", "OK"))
