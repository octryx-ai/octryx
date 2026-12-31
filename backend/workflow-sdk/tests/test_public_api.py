"""Protect the host contract in the isolated wheel test as well as in the checkout."""

import unittest
from importlib.metadata import requires

import octryx_workflow as sdk


class PublicApiTest(unittest.TestCase):
    def test_host_imports_remain_available(self):
        required = """
            Location Runtime TurnControl TurnHandle TurnRef TurnRefused TurnRequest dispatch
            Checkpoint Delivery EventStream lease_active EDGE_LOOP EDGE_NEXT WAIT Edge EdgeIssue
            Halt LoopProgress Node StepResult ancestors drive next_round resumable_loop select_exit
            topological_order validate_edges
        """.split()
        self.assertFalse(set(required).difference(sdk.__all__))
        for name in sdk.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(sdk, name))

    def test_core_remains_dependency_free(self):
        self.assertFalse(requires("octryx-workflow"))
