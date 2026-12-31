import unittest

from octryx_code_intelligence.ticket_references import MAX_REFERENCES, issue_references


class TicketReferenceTests(unittest.TestCase):
    def check(self, cases):
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(issue_references(message), expected)

    def test_qualified_numbers_keep_their_repository(self):
        self.check({
            "Fixes owner/repo#12, other/repo#12 and #12": ["owner/repo#12", "other/repo#12", "#12"],
            "Closes group/sub.group/deep/repo#3.": ["group/sub.group/deep/repo#3"],
            "See org/.github#4 (ABC-1/repo#5)": ["org/.github#4", "ABC-1/repo#5"],
            "git@host.test:owner/repo#6": ["owner/repo#6"],
        })  # fmt: skip

    def test_an_unusable_qualified_number_does_not_become_a_shorter_one(self):
        self.check({
            "owner/repo#0 owner/repo#12ab owner/repo#1234567890": [],
            "../repo#5 owner/../repo#5 owner/..#5 owner//repo#5 /ABC-1/repo#5": [],
            "user@host/repo#5 key=ABC-1/repo#5 a/ghp_abcdefghij0123456789#5": [],
            f"{'a' * 200}/{'b' * 200}#5": [],
        })  # fmt: skip

    def test_issue_urls_of_each_provider(self):
        urls = [
            "https://github.com/owner/repo/issues/5",
            "https://gitlab.example.test:8443/group/sub/repo/-/issues/6",
            "https://bitbucket.org/team/repo/issues/7",
            "https://dev.azure.com/org/My%20Project/_workitems/edit/8",
            "https://org.visualstudio.com/Project/_workitems/edit/9",
            "https://jira.example.test/browse/ABC-10",
            "http://example.test/jira/browse/ABC-11",
        ]
        for url in urls:
            for text in (url, f"See {url}.", f"[link]({url})", f"<{url}/>", f"{url}?token=private#note-1"):
                with self.subTest(text=text):
                    self.assertEqual(issue_references(text), [url])
        self.assertEqual(issue_references(",".join(urls)), urls)
        self.check({
            "https://bitbucket.org/team/repo/issues/7/fix-ABC-1": ["https://bitbucket.org/team/repo/issues/7"],
            "HTTPS://GitHub.com/Owner/Repo/issues/5": ["https://github.com/Owner/Repo/issues/5"],
        })  # fmt: skip

    def test_other_and_private_urls_give_nothing(self):
        self.check({
            "https://user:pass@jira.test/browse/ABC-1": [],
            "https://user:p,(ABC-2)@jira.test/browse/ABC-1": [],
            "https://token@github.com/owner/repo/issues/5": [],
            "https://github.com/ghp_abcdefghij0123456789/repo/issues/5": [],
            "https://github.com/owner/repo/pull/5 https://github.com/owner/repo/issues/0": [],
            "https://github.com/owner/../issues/5 https://github.com/owner/repo%2f/issues/5": [],
            "https://example.test/ABC-1?key=ABC-2#ABC-3 ftp://example.test/browse/ABC-1": [],
            "https://user:pass@jira.test/browse/ABC-1 for ABC-9": ["ABC-9"],
        })  # fmt: skip

    def test_azure_and_service_management_keys(self):
        self.check({
            "Fixes AB#123 and XAB#4, AB#0": ["AB#123"],
            "INC0012345 CHG0012345 RITM0012345 TASK0012345 PRB0012345": [
                "INC0012345", "CHG0012345", "RITM0012345", "TASK0012345", "PRB0012345"
            ],
            "Merge branch 'feature/INC0012345-fix'": ["INC0012345"],
            "INC12 XINC0012345 INC0012345A inc0012345": [],
        })  # fmt: skip

    def test_plain_keys_next_to_paths_are_still_found(self):
        self.check({
            "feature/ABC-1 docs/ABC-2.md#part ABC-3/#4": ["ABC-1", "ABC-2", "ABC-3"],
            "ABC-5#6": ["ABC-5"],
        })  # fmt: skip

    def test_references_read_back_as_themselves(self):
        found = issue_references(
            "ABC-1 #2 AB#3 INC0012345 a/b/c#4 https://github.com/o/r/issues/5 https://jira.test/browse/ABC-6"
        )
        self.assertEqual(len(found), 7)
        self.assertEqual(issue_references(" ".join(found)), found)

    def test_references_are_bounded(self):
        found = issue_references(" ".join(f"owner/repo#{number}" for number in range(1, 100)))
        self.assertEqual(len(found), MAX_REFERENCES)


if __name__ == "__main__":
    unittest.main()
