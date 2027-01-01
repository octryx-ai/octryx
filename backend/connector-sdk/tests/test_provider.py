import unittest

from octryx_connectors import Extension, Provider


class ToolDependencies(unittest.TestCase):
    def test_partial_install_removes_every_dispatch_reference(self):
        provider = Provider(
            key="reports", label="Reports",
            tools=((1, "summary", "reports:summary"), (2, "detail", "reports:detail")),
            mcp=("summary", "detail"),
            normalizers=(("detail", "reports:normalize"),),
            governed_read=("detail", "reports:read"),
            tool_requires_any=(("detail", ("archive", "store")),),
        )
        subset = provider.for_installation({"reports"})
        self.assertEqual(subset.tools, provider.tools[:1])
        self.assertEqual(subset.mcp, ("summary",))
        self.assertEqual(subset.normalizers, ())
        self.assertIsNone(subset.governed_read)
        for dependency in ("archive", "store"):
            self.assertIs(provider.for_installation({"reports", dependency}), provider)

    def test_invalid_dependencies_are_rejected(self):
        for rows in ((("missing", ("store",)),), (("summary", ()),),
                     (("summary", ("store",)), ("summary", ("archive",)))):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                Provider(key="reports", label="Reports", tools=((1, "summary", "reports:summary"),),
                         tool_requires_any=rows)


class Extensions(unittest.TestCase):
    def test_independent_contracts_and_versions(self):
        spec = Provider(key="reports", label="Reports", extensions=(
            Extension("knowledge.source", "reader"),
            Extension("review.bot", "comments"),
            Extension("review.bot", "new_comments", 2),
        ))
        self.assertEqual(spec.extension("knowledge.source"), "reader")
        self.assertEqual(spec.extension("review.bot", 2), "new_comments")
        self.assertIsNone(spec.extension("review.bot", 3))
        self.assertIsNone(spec.extension("workflow.rules"))
        with self.assertRaises(ValueError):
            Provider(key="reports", label="Reports", extensions=spec.extensions * 2)

    def test_invalid_extension_targets_and_versions(self):
        for args in [("review.bot", "..other"), ("review.bot", "app.secret"), ("bot", "reader"),
                     ("review.bot", "reader", 0), ("review.bot", "reader", True)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Extension(*args)
