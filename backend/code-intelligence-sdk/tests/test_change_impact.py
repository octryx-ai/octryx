"""The combined impact of several changed files, with no host or database imports."""

import unittest

from octryx_code_intelligence import Link, Ref, Snapshot, Workspace


def file(path):
    return {"id": path, "node_type": "file", "path": path, "line_start": 1, "line_end": 5}


def edge(source, target, relation="calls"):
    return {"id": f"{source}:{target}:{relation}", "source_node_id": source, "target_node_id": target,
            "relation": relation, "confidence": "EXTRACTED", "line": 2}


def workspace(names, edges):
    return Workspace([Snapshot("r", "v", [file(name) for name in names], edges)], [])


def paths(rows):
    return [row["path"] for row in rows]


def changed(*names):
    return [("r", "v", name) for name in names]


class ChangeImpactTests(unittest.TestCase):
    def test_a_changed_file_is_affected_only_by_another_changed_file(self):
        graph = workspace("abcd", [edge("b", "a"), edge("c", "b"), edge("c", "a")])
        both = graph.change_impact(changed("a", "b"))
        self.assertEqual(paths(both["affected_files"]), ["b", "c"])
        self.assertEqual(paths(both["analyzed_files"]), ["a", "b"])
        self.assertEqual(both["limits_reached"], [])
        # In a cycle each of two changed files depends on the other one, but a file never affects itself.
        cycle = workspace("ab", [edge("a", "b"), edge("b", "a")])
        self.assertEqual(paths(cycle.change_impact(changed("a", "b"))["affected_files"]), ["a", "b"])
        self.assertEqual(paths(cycle.change_impact(changed("a"))["affected_files"]), ["b"])

    def test_many_changed_files_equal_the_union_of_single_ones(self):
        names = "abcdefgh"
        edges = [edge(names[i], names[j]) for i, j in ((1, 0), (2, 1), (3, 2), (0, 3), (5, 4), (6, 5), (6, 0), (7, 6))]
        graph = workspace(names, edges)
        for depth in (1, 2, 3, 8):
            for picked in ("ab", "abc", "adeg", names):
                with self.subTest(depth=depth, picked=picked):
                    single = [graph.change_impact(changed(name), depth=depth)["affected_files"] for name in picked]
                    union = sorted({path for rows in single for path in paths(rows)})
                    result = graph.change_impact(changed(*picked), depth=depth)
                    self.assertEqual(paths(result["affected_files"]), union)

    def test_the_order_of_rows_and_inputs_does_not_matter(self):
        edges = [edge("b", "a"), edge("c", "b"), edge("d", "a")]
        first = workspace("abcd", edges).change_impact(changed("a", "b"), max_nodes=3)
        again = workspace("dcba", edges[::-1]).change_impact(changed("b", "a", "b"), max_nodes=3)
        self.assertEqual(first, again)

    def test_containment_alone_affects_nothing(self):
        graph = workspace("abc", [edge("b", "a", "contains"), edge("c", "b", "imports")])
        self.assertEqual(paths(graph.change_impact(changed("a"))["affected_files"]), ["c"])

    def test_code_does_not_depend_on_its_test(self):
        edges = [edge("a", "tests/test_a", "tested_by"), edge("caller", "a")]
        graph = workspace(["a", "caller", "tests/test_a"], edges)
        alone = graph.change_impact(changed("tests/test_a"))
        self.assertEqual((alone["affected_files"], paths(alone["test_candidates"])), ([], ["tests/test_a"]))
        both = graph.change_impact(changed("a", "tests/test_a"))
        self.assertEqual(paths(both["affected_files"]), ["caller"])
        self.assertEqual(paths(both["test_candidates"]), ["tests/test_a"])

    def test_every_bound_is_reported(self):
        chain = workspace("abcd", [edge("b", "a"), edge("c", "b"), edge("d", "c")])
        for limits, expected, reason in (
            ({"depth": 2}, ["b", "c"], "depth_limit"),
            ({"max_nodes": 2}, ["b"], "node_limit"),
            ({"max_files": 1}, ["b"], "file_limit"),
        ):
            with self.subTest(reason=reason):
                result = chain.change_impact(changed("a"), **limits)
                self.assertEqual((paths(result["affected_files"]), result["limits_reached"]), (expected, [reason]))
        self.assertEqual(chain.change_impact(changed("a"), depth=3)["limits_reached"], [])
        cut = chain.change_impact(changed("a", "b", "c", "d"), max_nodes=4)
        self.assertEqual((paths(cut["analyzed_files"]), cut["limits_reached"]), (["a", "b", "c"], ["seed_limit"]))
        tests = workspace(["a", "test_b", "test_c"], [edge("test_b", "a"), edge("test_c", "a")])
        self.assertIn("test_limit", tests.change_impact(changed("a"), max_files=1)["limits_reached"])
        with self.assertRaises(ValueError):
            chain.change_impact(changed("a"), max_files=0)

    def test_an_unknown_file_or_revision_is_not_analyzed(self):
        graph = workspace("ab", [edge("b", "a")])
        result = graph.change_impact([("r", "old", "a"), ("other", "v", "a"), ("r", "v", "missing")])
        self.assertEqual((result["analyzed_files"], result["affected_files"]), ([], []))

    def test_a_verified_link_crosses_repositories(self):
        api = Snapshot("api", "one", [file("api")], [])
        web = Snapshot("web", "two", [file("client"), file("page")], [edge("page", "client")])
        link = Link(Ref("web", "two", "client"), Ref("api", "one", "api"), "consumes", "client", 2)
        result = Workspace([api, web], [link]).change_impact([("api", "one", "api"), ("web", "two", "page")])
        self.assertEqual(result["affected_files"], [
            {"repository": "web", "revision": "two", "path": "client"},
            {"repository": "web", "revision": "two", "path": "page"},
        ])


if __name__ == "__main__":
    unittest.main()
