"""Strict runtime resolution uses explicit bindings and relative paths only, never a suffix match."""

import unittest

from octryx_code_intelligence.deployment import configuration_report
from octryx_code_intelligence.runtime_gaps import RuntimeGap, runtime_reference_gaps

SOURCE = "app.ini"
TARGET = "green/settings.json"
FILES = {SOURCE: "load=/etc/green/settings.json", TARGET: ""}
ROOTS = {"/srv": "blue"}


def files_of(content, *targets):
    return {SOURCE: content, **dict.fromkeys(targets or (TARGET,), "")}


class StrictCase(unittest.TestCase):
    def scan(self, files, roots=None, **options):
        """Return all edge targets and the gaps, after checking that both reports agree."""
        graph, diagnostics = configuration_report(files, runtime_roots=roots, **options)
        report = runtime_reference_gaps(files, runtime_roots=roots, **options)
        self.assertEqual((report.unresolved, report.incomplete), (diagnostics.unresolved, diagnostics.incomplete))
        self.assertEqual(len(report.gaps), report.unresolved)
        return [edge["target_node_id"] for edge in graph["edges"]], report.gaps

    def assert_gap(self, files, reason, candidates=(), *, line=1, roots=None):
        expected = RuntimeGap(SOURCE, line, reason, tuple(candidates), False)
        self.assertEqual(self.scan(files, roots, strict_runtime=True), ([], (expected,)))

    def assert_resolved(self, files, target, roots=None):
        for strict in (False, True):
            with self.subTest(strict=strict):
                self.assertEqual(self.scan(files, roots, strict_runtime=strict), ([f"file:{target}"], ()))


class UnboundTests(StrictCase):
    def test_a_unique_suffix_is_only_a_candidate(self):
        self.assert_gap(FILES, "unbound_suffix_match", (TARGET,), roots=ROOTS)

    def test_strict_mode_does_not_need_any_binding(self):
        for roots in (None, {}):
            with self.subTest(roots=roots):
                self.assert_gap(FILES, "unbound_suffix_match", (TARGET,), roots=roots)

    def test_variables_and_expanded_absolute_paths(self):
        cases = (
            ("load=${APP_DIR}/green/settings.json", 1),
            ("load=$APP_DIR/green/settings.json", 1),
            ("BASE=/etc/green\nload=${BASE}/settings.json", 2),
        )
        for content, line in cases:
            with self.subTest(content=content):
                self.assert_gap(files_of(content), "unbound_suffix_match", (TARGET,), line=line, roots=ROOTS)

    def test_several_suffix_matches_stay_ambiguous(self):
        targets = ("a/green/settings.json", "b/green/settings.json")
        self.assert_gap(files_of(FILES[SOURCE], *targets), "ambiguous_suffix", targets, roots=ROOTS)

    def test_other_reasons_do_not_change(self):
        cases = (
            ("load=/etc/other/settings.json", "filename_only", (TARGET,)),
            ("load=/etc/other/none.json", "external_or_missing", ()),
            ("load=${APP_DIR}/other/none.json", "unbound_path", ()),
            ("load=/etc/../green/settings.json", "parent_segment", ()),
        )
        for content, reason, candidates in cases:
            with self.subTest(reason=reason):
                self.assert_gap(files_of(content), reason, candidates, roots=ROOTS)

    def test_results_do_not_repeat_the_runtime_path(self):
        options = {"runtime_roots": ROOTS, "strict_runtime": True}
        for result in (configuration_report(FILES, **options), runtime_reference_gaps(FILES, **options)):
            self.assertNotIn("/etc", repr(result))


class ResolvedTests(StrictCase):
    def test_explicit_bindings_resolve(self):
        self.assert_resolved(FILES, TARGET, {"/etc": ""})
        self.assert_resolved(files_of("load=${APP_DIR}/settings.json"), TARGET, {"${APP_DIR}": "green"})
        self.assert_resolved(files_of("BASE=/etc\nload=${BASE}/settings.json"), TARGET, {"/etc": "green"})

    def test_relative_paths_resolve(self):
        for content in ("load=green/settings.json", "ROOT=green\nload=${ROOT}/settings.json"):
            with self.subTest(content=content):
                self.assert_resolved(files_of(content), TARGET, ROOTS)

    def test_a_missing_bound_target_does_not_fall_back(self):
        self.assert_gap(files_of("load=/srv/green/settings.json"), "bound_target_missing", roots=ROOTS)

    def test_the_default_still_accepts_a_unique_suffix(self):
        expected = ([f"file:{TARGET}"], ())
        self.assertEqual(self.scan(FILES, ROOTS), expected)
        self.assertEqual(self.scan(FILES, ROOTS, strict_runtime=False), expected)


if __name__ == "__main__":
    unittest.main()
