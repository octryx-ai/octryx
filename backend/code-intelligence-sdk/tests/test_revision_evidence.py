import unittest

from octryx_code_intelligence.revision_evidence import CommitIndex, RevisionPin, revision_pins


def prefixes(text):
    return [pin.prefix for pin in revision_pins(text)[0]]


class RevisionPinTests(unittest.TestCase):
    def test_a_component_name_followed_by_its_value(self):
        text = (
            "configMapGenerator:\n"
            "  - name: commit.payments-api\n"
            "    value: 20260102030405-abc1234-main\n"
            "  - name: commit.any.other_part\n"
            '    value: "20260102030406-def5678-release-1.2"  # note\n'
        )
        self.assertEqual(
            revision_pins(text),
            ([RevisionPin("abc1234", 3, "payments-api"), RevisionPin("def5678", 5, "any.other_part")], True),
        )

    def test_component_keys_with_nested_and_direct_values(self):
        text = "commit.web:\n  value: 20260102-abc1234-x\ncommit.job: 0a1b2c3d\nplain:\n  value: 0a1b2c3d\n"
        self.assertEqual(
            revision_pins(text)[0], [RevisionPin("abc1234", 2, "web"), RevisionPin("0a1b2c3d", 3, "job")]
        )

    def test_release_tags_count_under_any_key(self):
        text = (
            "image: registry.example:5000/team/web:20260102-030405-abc1234-main@sha256:00\n"
            "newTag: 1767322800-def5678\n"
        )
        self.assertEqual(prefixes(text), ["abc1234", "def5678"])

    def test_values_that_are_not_pins(self):
        text = (
            "id: 12345678-1234-1234-1234-123456789012\n"
            "order: 20260102-1234567-x\n"
            "short: 20260102-abc123-main\n"
            "upper: 20260102-ABC1234-main\n"
            "commit.timeout: 1234567\n"
            "sentence: see 20260102-abc1234-main\n"
            "# commit.web: abc1234\n"
            "text: |\n  commit.web: abc1234\n"
        )
        self.assertEqual(revision_pins(text), ([], True))
        self.assertEqual(prefixes("commit.web: 20260102-1234567-x\n"), ["1234567"])

    def test_repeated_pins_are_one_and_limits_are_reported(self):
        text = "a: 20260102-abc1234-x\nb: 20260102-abc1234-x\nc: 20260102-def5678-x\n"
        self.assertEqual(prefixes(text), ["abc1234", "def5678"])
        self.assertEqual(revision_pins(text, limit=1), ([RevisionPin("abc1234", 1)], False))
        self.assertFalse(revision_pins("a: 20260102-abc1234-x\nb: [1, 2\n")[1])


class CommitIndexTests(unittest.TestCase):
    def test_a_unique_commit_keeps_all_of_its_files(self):
        commit = "abc1234" + "0" * 33
        index = CommitIndex(["abc1234", "fffffff"])
        index.add("api", commit)
        index.add("api", commit, "a.py", "1")
        index.add("api", commit, "b.py", "2")
        index.add("api", "abc1235" + "0" * 33, "c.py", "3")
        state, match = index.resolve("abc1234")
        self.assertEqual((state, match.repository, match.commit), ("unique", "api", commit))
        self.assertEqual(match.files, {"a.py": "1", "b.py": "2"})
        self.assertEqual(index.resolve("fffffff"), ("unknown", None))
        self.assertEqual(index.resolve("not asked"), ("unknown", None))

    def test_two_commits_or_two_repositories_are_ambiguous(self):
        first, second = "abc1234" + "0" * 33, "abc1234" + "1" * 33
        index = CommitIndex(["abc1234", "abc12340"])
        index.add("api", first)
        index.add("api", second)
        self.assertEqual(index.resolve("abc1234"), ("ambiguous", None))
        self.assertEqual(index.resolve("abc12340")[1].commit, first)
        index.add("fork", first)
        self.assertEqual(index.resolve("abc12340"), ("ambiguous", None))

    def test_incomplete_ids_are_refused(self):
        with self.assertRaises(ValueError):
            CommitIndex(["abc"])
        with self.assertRaises(ValueError):
            CommitIndex(["abc1234"]).add("api", "abc1234")


if __name__ == "__main__":
    unittest.main()
