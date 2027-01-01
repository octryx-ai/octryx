import unittest

from octryx_knowledge.schema import SchemaRules


class TaxonomyCycleTests(unittest.TestCase):
    def test_only_pairs_on_a_cycle_are_reported(self):
        loop = [("a", "b"), ("b", "c"), ("c", "a")]
        tail = [("leaf", "a"), ("c", "root")]
        self.assertEqual(SchemaRules().cyclic_pairs([*loop, *tail]), frozenset(loop))

    def test_a_bridge_between_two_cycles_is_not_cyclic(self):
        loops = [("a", "b"), ("b", "a"), ("x", "y"), ("y", "x")]
        self.assertEqual(SchemaRules().cyclic_pairs([*loops, ("b", "x")]), frozenset(loops))

    def test_a_shared_ancestor_is_no_cycle(self):
        diamond = [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]
        self.assertEqual(SchemaRules().cyclic_pairs(diamond), frozenset())

    def test_an_observation_can_contradict_an_approved_path(self):
        rules = SchemaRules(broader=(("Port", "Network"), ("Network", "Infrastructure")))
        observed = [("infrastructure", "port"), ("Port", "Network"), ("Port", "Shipping")]
        self.assertEqual(rules.cyclic_pairs(observed), frozenset(observed[:2]))

    def test_long_chains_do_not_recurse(self):
        chain = [(str(n), str(n + 1)) for n in range(5000)]
        self.assertEqual(SchemaRules().cyclic_pairs(chain), frozenset())
        self.assertEqual(len(SchemaRules().cyclic_pairs([*chain, ("5000", "0")])), 5001)


if __name__ == "__main__":
    unittest.main()
