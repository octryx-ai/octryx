"""Unresolved runtime sites carry a fixed reason and only supplied paths as candidates."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence import deployment, runtime_gaps
from octryx_code_intelligence.deployment import configuration_report
from octryx_code_intelligence.runtime_gaps import MAX_CANDIDATES, RuntimeGap, RuntimeGapReport, runtime_reference_gaps
from octryx_code_intelligence.static_paths import MAX_BINDINGS, MAX_VALUE

SOURCE = "env/a.properties"


def files_of(content, *targets):
    return {SOURCE: content, **dict.fromkeys(targets, "")}


class GapCase(unittest.TestCase):
    def report(self, files, roots=None):
        """Return the gaps after checking them against the counts of the graph scan."""
        report = runtime_reference_gaps(files, runtime_roots=roots)
        diagnostics = configuration_report(files, runtime_roots=roots)[1]
        self.assertEqual((report.unresolved, report.incomplete), (diagnostics.unresolved, diagnostics.incomplete))
        self.assertEqual(len(report.gaps), report.unresolved)
        return report

    def assert_gap(self, files, reason, candidates=(), *, line=1, roots=None):
        expected = RuntimeGap(SOURCE, line, reason, tuple(candidates), False)
        self.assertEqual(self.report(files, roots).gaps, (expected,))

    def assert_no_runtime_edges(self, files):
        edges = configuration_report(files)[0]["edges"]
        self.assertEqual([edge for edge in edges if edge["relation"] == "runtime_reference"], [])


class ReasonTests(GapCase):
    def test_a_variable_without_a_usable_value_is_unbound(self):
        self.assert_gap(files_of("load=${APP_DIR}/conf/run.ini\n"), "unbound_path")
        self.assert_gap(files_of("load=$APP_DIR/conf/run.ini\n"), "unbound_path")
        for definition in ("root=${root}", "root=https://example.org", "[one]\nroot=conf\n[two]"):
            with self.subTest(definition=definition):
                content = f"{definition}\nload=${{root}}/run.ini\n"
                self.assert_gap(files_of(content, "conf/run.ini"), "unbound_path", line=content.count("\n"))

    def test_repeated_definitions_conflict(self):
        content = "root=one\nroot=two\nload=${root}/conf/run.ini\n"
        self.assert_gap(files_of(content, "conf/run.ini"), "conflicting_definitions", line=3)

    def test_a_definition_that_contradicts_a_binding_conflicts(self):
        content = "APP_DIR=/srv/other\nload=${APP_DIR}/conf/run.ini\n"
        self.assert_gap(
            files_of(content, "a/conf/run.ini"), "conflicting_definitions", line=2, roots={"${APP_DIR}": "a"}
        )

    def test_an_unusable_definition_of_a_bound_variable_conflicts(self):
        use = "load=${APP_DIR}/conf/run.ini\n"
        cases = (
            ("unreadable value", "APP_DIR=https://example.org\n" + use, 2),
            ("dependent definition", "APP_DIR=https://example.org\nSUB=${APP_DIR}/conf\nload=${SUB}/run.ini\n", 3),
            ("later definition", use + "APP_DIR=/opt/app\n", 1),
            ("earlier section", "[one]\nAPP_DIR=/opt/app\n[two]\n" + use, 4),
        )
        roots = {"${APP_DIR}": "a", "/opt/app": "a"}
        for name, content, line in cases:
            with self.subTest(case=name):
                self.assert_gap(files_of(content, "a/conf/run.ini"), "conflicting_definitions", line=line, roots=roots)

    def test_conflicts_reach_dependent_definitions(self):
        for dependant in ("${APP_DIR}", "${APP_DIR}/conf"):
            with self.subTest(dependant=dependant):
                content = f"APP_DIR=one\nAPP_DIR=two\nSUB={dependant}\nload=${{SUB}}/run.ini\n"
                self.assert_gap(files_of(content), "conflicting_definitions", line=4)

    def test_several_suffix_matches_are_listed_in_order(self):
        files = files_of("load=/opt/app/conf/run.ini\n", "b/conf/run.ini", "a/conf/run.ini", "run.ini")
        self.assert_gap(files, "ambiguous_suffix", ("a/conf/run.ini", "b/conf/run.ini"))

    def test_only_the_longest_matching_suffix_supplies_candidates(self):
        files = files_of("load=/opt/x/conf/run.ini\n", "a/x/conf/run.ini", "b/x/conf/run.ini", "c/conf/run.ini")
        self.assert_gap(files, "ambiguous_suffix", ("a/x/conf/run.ini", "b/x/conf/run.ini"))

    def test_an_undefined_variable_with_several_matches_is_ambiguous(self):
        files = files_of("load=${APP_DIR}/conf/run.ini\n", "a/conf/run.ini", "b/conf/run.ini")
        self.assert_gap(files, "ambiguous_suffix", ("a/conf/run.ini", "b/conf/run.ini"))

    def test_two_possible_base_directories_are_ambiguous(self):
        files = files_of("ROOT=conf\nload=$ROOT/run.ini\n", "env/conf/run.ini", "conf/run.ini")
        self.assert_gap(files, "ambiguous_suffix", ("conf/run.ini", "env/conf/run.ini"), line=2)

    def test_a_missing_bound_target_does_not_suggest_suffix_matches(self):
        files = files_of("load=/opt/app/conf/run.ini\n", "b/conf/run.ini", "c/conf/run.ini")
        self.assert_gap(files, "bound_target_missing", roots={"/opt/app": "a"})

    def test_paths_without_any_match_may_be_external(self):
        for content, line in (("load=/opt/conf/none.ini\n", 1), ("ROOT=conf\nload=${ROOT}/none.ini\n", 2)):
            with self.subTest(content=content):
                self.assert_gap(files_of(content, "run.ini"), "external_or_missing", line=line)

    def test_runtime_paths_with_a_parent_segment_are_not_evaluated(self):
        cases = (
            ("/opt/app/../conf/run.ini", None),
            ("${APP_DIR}/../conf/run.ini", None),
            ("${APP_DIR}/../conf/run.ini", {"${APP_DIR}": "a"}),
        )
        for value, roots in cases:
            with self.subTest(value=value, roots=roots):
                self.assert_gap(files_of(f"load={value}\n", "conf/run.ini"), "parent_segment", roots=roots)

    def test_a_path_supplied_twice_is_omitted_from_the_inventory(self):
        files = files_of("load=/opt/app/conf/run.ini\n", "a/conf/run.ini", "./a/conf/run.ini")
        for roots in (None, {"/opt/app": "a"}):
            with self.subTest(roots=roots):
                self.assert_gap(files, "inventory_omitted", ("a/conf/run.ini",), roots=roots)
                self.assertTrue(self.report(files, roots).incomplete)


class ReportTests(GapCase):
    def test_resolved_and_empty_input_has_no_gaps(self):
        for files in ({}, files_of("load=/opt/conf/run.ini\n", "conf/run.ini")):
            with self.subTest(files=files):
                self.assertEqual(self.report(files), RuntimeGapReport((), 0, False))

    def test_rows_are_ordered_and_do_not_repeat_values(self):
        content = "one=/opt/marker/none.ini\ntwo=${MARKER}/none.ini\n"
        files = {"z/b.env": content, "a/b.env": content}
        report = self.report(files)
        self.assertEqual([(gap.path, gap.line) for gap in report.gaps],
                         [("a/b.env", 1), ("a/b.env", 2), ("z/b.env", 1), ("z/b.env", 2)])  # fmt: skip
        self.assertNotIn("marker", repr(report).lower())
        self.assertNotIn("none.ini", repr(report))

    def test_unexpanded_variables_after_the_start_are_a_documented_exclusion(self):
        for value in ("/opt/${ENV}/run.ini", "${ROOT}/${ENV}/run.ini", "conf/${ENV}.ini"):
            with self.subTest(value=value):
                files = files_of(f"load={value}\n", "opt/run.ini", "conf/run.ini")
                self.assertEqual(self.report(files), RuntimeGapReport((), 0, False))
                self.assert_no_runtime_edges(files)

    def test_malformed_bindings_are_rejected(self):
        with self.assertRaises(ValueError):
            runtime_reference_gaps({}, runtime_roots={"relative": "a"})


class LimitTests(GapCase):
    def test_candidates_are_capped_and_marked(self):
        content = "load=/opt/conf/run.ini\n"
        for extra in (0, 1):
            with self.subTest(extra=extra):
                targets = [f"d{number:03}/conf/run.ini" for number in range(MAX_CANDIDATES + extra)]
                (gap,) = self.report(files_of(content, *targets)).gaps
                self.assertEqual(gap.candidates, tuple(targets[:MAX_CANDIDATES]))
                self.assertEqual(gap.candidates_truncated, bool(extra))

    def test_the_row_limit_keeps_the_count_and_marks_the_report(self):
        files = files_of("one=/opt/conf/a.ini\ntwo=/opt/conf/b.ini\n")
        with patch.object(runtime_gaps, "MAX_GAPS", 1):
            report = runtime_reference_gaps(files)
        self.assertEqual((len(report.gaps), report.unresolved, report.incomplete), (1, 2, True))

    def test_a_path_that_needs_an_omitted_definition_marks_the_report(self):
        filler = "".join(f"V{number}=a\n" for number in range(MAX_BINDINGS))
        cases = (
            ("LAST=conf\nload=${LAST}/run.ini\n", 1),
            ("LAST=conf\nNEXT=${LAST}\nload=${NEXT}/run.ini\n", 1),
            ("LAST=conf\nload=/opt/${LAST}/run.ini\n", 0),
            ("LAST=conf/run.ini\nload=${LAST}\n", 0),
        )
        for content, unresolved in cases:
            with self.subTest(content=content):
                files = files_of(filler + content, "conf/run.ini")
                report = self.report(files)
                self.assertEqual([gap.reason for gap in report.gaps], ["unbound_path"] * unresolved)
                self.assertTrue(report.incomplete)
                self.assert_no_runtime_edges(files)

    def test_omitted_definitions_outside_paths_do_not_mark_the_report(self):
        filler = "".join(f"V{number}=a\n" for number in range(MAX_BINDINGS + 10))
        for content in ("", "LAST=conf\n", "LAST=conf\nname=${LAST}\n", "LAST=conf\nurl=https://${LAST}/run.ini\n",
                        "LAST=conf\nfolder=/opt/${LAST}\n", "LAST=conf\n[next]\nROOT=x\nname=${ROOT}\n"):  # fmt: skip
            with self.subTest(content=content):
                self.assertEqual(self.report(files_of(filler + content)), RuntimeGapReport((), 0, False))

    def test_omitted_input_marks_the_report(self):
        content = "load=/opt/conf/none.ini\n"
        for limits in ({"MAX_FILE_CHARS": 10}, {"MAX_TOTAL_CHARS": 10}):
            with self.subTest(limits=limits), patch.multiple(deployment, **limits):
                self.assertEqual(self.report(files_of(content)), RuntimeGapReport((), 0, True))
        oversized = "load=/opt/" + "a" * MAX_VALUE + "/none.ini\n"
        self.assertEqual(self.report(files_of(oversized)), RuntimeGapReport((), 0, True))


if __name__ == "__main__":
    unittest.main()
